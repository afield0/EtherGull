// SPDX-License-Identifier: GPL-2.0-only
#include "discovery.h"
#include <pcap/pcap.h>
#include <linux/if_packet.h>
#include <net/if.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>

static pcap_t *open_listener(int port)
{
    static const uint8_t groups[][6] = {
        {1,128,194,0,0,14}, {1,128,194,0,0,3}, {1,128,194,0,0,0},
        {1,0,12,204,204,204}, {0x33,0x33,0,0,0,1}
    };
    char name[IF_NAMESIZE], err[PCAP_ERRBUF_SIZE];
    snprintf(name, sizeof(name), "eth%d", port);
    pcap_t *h = pcap_create(name, err);
    if (!h) {
        fprintf(stderr, "%s discovery: %s\n", name, err);
        return NULL;
    }
    if (pcap_set_snaplen(h, 2048) || pcap_set_timeout(h, 100) ||
        pcap_set_buffer_size(h, 256*1024) || pcap_set_promisc(h, 0)) goto fail;
    if (pcap_activate(h) < 0 || pcap_datalink(h) != DLT_EN10MB ||
        pcap_setdirection(h, PCAP_D_IN) || pcap_setnonblock(h, 1, err)) goto fail;
    struct bpf_program filter;
    const char *expr =
        "ether dst 01:80:c2:00:00:0e or ether dst 01:80:c2:00:00:03 or "
        "ether dst 01:80:c2:00:00:00 or ether dst 01:00:0c:cc:cc:cc or "
        "ether proto 0x8100 or ether proto 0x88a8 or ether proto 0x8892 or "
        "ether proto 0x88a4 or ether proto 0x88b8 or (icmp6 and ip6[40] = 134) or "
        "(ip and (tcp port 502 or tcp port 44818 or udp port 44818 or udp port 2222))";
    if (pcap_compile(h, &filter, expr, 1, PCAP_NETMASK_UNKNOWN)) goto fail;
    int rc = pcap_setfilter(h, &filter);
    pcap_freecode(&filter);
    if (rc) goto fail;
    struct packet_mreq req = {.mr_ifindex = if_nametoindex(name),
                              .mr_type = PACKET_MR_MULTICAST, .mr_alen = 6};
    for (size_t i=0; i<sizeof(groups)/sizeof(groups[0]); ++i) {
        memcpy(req.mr_address, groups[i], 6);
        if (setsockopt(pcap_fileno(h), SOL_PACKET, PACKET_ADD_MEMBERSHIP, &req, sizeof(req))) {
            perror("discovery multicast membership");
            pcap_close(h);
            return NULL;
        }
    }
    return h;
fail:
    fprintf(stderr, "%s discovery: %s\n", name, pcap_geterr(h));
    pcap_close(h);
    return NULL;
}

void close_listener(Listener *l)
{
    if (l->handle) pcap_close(l->handle);
    *l = (Listener){0};
}

void update_listener(Listener *l, int port, bool up, int64_t now)
{
    if (!up) { close_listener(l); return; }
    if (!l->handle && now >= l->retry) {
        l->handle = open_listener(port);
        l->retry = now+15;
        if (l->handle) {
            printf("eth%d listening for LLDP/CDP\n", port);
            fflush(stdout);
        }
    }
    // Bound work per refresh even if the network is busy.
    for (int i=0; l->handle && i<32; ++i) {
        struct pcap_pkthdr *header;
        const u_char *data;
        int rc = pcap_next_ex(l->handle, &header, &data);
        if (rc == 0) break;
        if (rc < 0) {
            fprintf(stderr, "eth%d capture: %s\n", port, pcap_geterr(l->handle));
            close_listener(l);
            l->retry = now+15;
            break;
        }
        observe(l, data, header->caplen, now);
        Neighbor ad;
        if (header->caplen != header->len || !decode_neighbor(data, header->caplen, &ad))
            continue;
        const Neighbor *old = lookup(&l->cache, ad.protocol, now);
        if (!old || memcmp(ad.source, old->source, 6) || strcmp(ad.name, old->name) ||
            strcmp(ad.port, old->port) || ad.vlan != old->vlan ||
            strcmp(ad.address, old->address) || !ad.ttl) {
            printf("eth%d %s name=%s port=%s vlan=%u address=%s ttl=%u\n",
                   port, ad.protocol == LLDP ? "LLDP" : "CDP", ad.name, ad.port,
                   ad.vlan, ad.address, ad.ttl);
            fflush(stdout);
        }
        remember(&l->cache, &ad, now);
    }
}
