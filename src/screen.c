// SPDX-License-Identifier: GPL-2.0-only
#include "link.h"
#include <stdio.h>
#include <ctype.h>
#include <string.h>

enum { NAVY=0x0863, PANEL=0x1105, RULE=0x2229, ICE=0xefbf, MUTED=0x95b9,
       MINT=0x47d6, AMBER=0xfe28, CYAN=0x455f };

static void center(Surface *s, int x, int y, int scale, uint16_t color, const char *str)
{
    text_at(s, x-text_width(str,scale)/2, y, scale, color, str);
}

static void errors(Surface *s, int center_x, int64_t count)
{
    char buf[16] = "--";
    if (count > 999999999) snprintf(buf, sizeof(buf), "999999999+");
    else if (count >= 0) snprintf(buf, sizeof(buf), "%lld", (long long)count);
    center(s, center_x, 209, count > 999999 ? 2 : 3, count > 0 ? AMBER : ICE, buf);
}

static void header(Surface *s, const Links *links)
{
    rect(s, 0, 0, WIDTH, HEIGHT, NAVY);
    rect(s, 0, 0, WIDTH, 37, PANEL);
    // A gull in flight.
    for (int i = 0; i < 12; ++i) {
        int rise = (i*i)/14;
        rect(s, 10+i, 12+rise, 3, 3, CYAN);
        rect(s, 34-i, 12+rise, 3, 3, CYAN);
    }
    text_at(s, 44, 11, 2, ICE, "ETHERGULL");
    for (int i = 0; i < 2; ++i) {
        int x = 172 + 74*i;
        enum Carrier state = links->ports[i].state;
        uint16_t c = state == UP ? MINT : state == DOWN ? AMBER : MUTED;
        rect(s, x, 15, 6, 6, c);
        text_at(s, x+11, 11, 2, links->active == i ? ICE : MUTED, i ? "ETH1" : "ETH0");
        if (links->active == i) rect(s, x-3, 34, 63, 3, c);
    }
}

void draw_links(Surface *s, const Links *links)
{
    header(s, links);
    const Port *p = &links->ports[links->active];
    if (p->state == UP) {
        center(s, 160, 48, 2, MINT, "LINK UP");
        if (p->mbps && p->mbps <= 1000) {
            char buf[8];
            snprintf(buf, sizeof(buf), "%u", p->mbps);
            int width = text_width(buf, 8);
            int x = (WIDTH - width - 12 - text_width("Mbps", 3))/2;
            text_at(s, x, 72, 8, ICE, buf);
            text_at(s, x+width+12, 107, 3, MINT, "Mbps");
        } else center(s, 160, 87, 3, ICE, "SPEED UNKNOWN");
    } else {
        int down = p->state == DOWN;
        center(s, 160, 59, 4, down ? AMBER : MUTED, down ? "NO LINK" : "WAITING");
        center(s, 160, 106, 2, ICE, down ? "CONNECT ETHERNET" : "CHECKING PORTS");
    }
    rect(s, 12, 141, 296, 1, RULE);
    const char *duplex = p->full == ON ? "FULL DUPLEX" : p->full == OFF ? "HALF DUPLEX" : "DUPLEX --";
    const char *autoneg = p->autoneg == ON ? "AUTO NEG ON" : p->autoneg == OFF ? "AUTO NEG OFF" : "AUTO NEG --";
    center(s, 80, 153, 2, p->full == OFF ? AMBER : ICE, duplex);
    center(s, 240, 153, 2, ICE, autoneg);
    rect(s, 0, 178, WIDTH, 62, PANEL);
    rect(s, 159, 149, 1, 21, RULE);
    rect(s, 159, 188, 1, 42, RULE);
    center(s, 80, 186, 2, MUTED, "RX ERRORS");
    center(s, 240, 186, 2, MUTED, "TX ERRORS");
    errors(s, 80, p->rx_errors);
    errors(s, 240, p->tx_errors);
}

// Limit long IDs to two rows. Keep the suffix, which often identifies the jack.
static void field(Surface *s, int y, const char *value)
{
    char buf[51] = {0};
    size_t size = strlen(value);
    if (size > 50) snprintf(buf, sizeof(buf), "%.23s...%.24s", value, value+size-24);
    else memcpy(buf, value, size);
    for (char *p=buf; *p; ++p) {
        int c = toupper((unsigned char)*p);
        *p = isalnum(c) || strchr(" .:/_-()+", c) ? c : '?';
    }
    if (size > 25) {
        text_at(s, 10, y+17, 2, ICE, buf+25);
        buf[25] = 0;
    }
    text_at(s, 10, y, 2, ICE, buf);
}

void draw_neighbor(Surface *s, const Links *links, const Neighbor *ad)
{
    header(s, links);
    int lldp = ad->protocol == LLDP;
    text_at(s, 10, 46, 2, MINT, lldp ? "LLDP NEIGHBOR" : "CDP NEIGHBOR");
    field(s, 68, ad->name);
    rect(s, 10, 105, 300, 1, RULE);
    text_at(s, 10, 115, 2, MUTED, "PORT");
    char vlan[24];
    const char *label = lldp ? "PVID" : "NATIVE VLAN";
    if (ad->vlan) snprintf(vlan, sizeof(vlan), "%s %u", label, ad->vlan);
    else snprintf(vlan, sizeof(vlan), "%s --", label);
    text_at(s, 310-text_width(vlan,2), 115, 2, CYAN, vlan);
    field(s, 137, ad->port);
    rect(s, 0, 176, WIDTH, 64, PANEL);
    text_at(s, 10, 184, 2, MUTED, ad->management || !ad->address[0] ? "MANAGEMENT IP" : "ADVERTISED IP");
    field(s, 204, ad->address[0] ? ad->address : "--");
}

#include "diagnostics.h"
#include <stdlib.h>

static void row(Surface *s,int n,const char *key,const char *value)
{
    int y=78+n*27;
    if (n%2==0) rect(s,0,y-6,320,26,PANEL);
    text_at(s,10,y,2,MUTED,key);
    if (!*value) value="--";
    int scale=text_width(value,2)+text_width(key,2)>292?1:2;
    int color=!strcmp(value,"FAIL") || !strcmp(value,"NO REPLY") ||
              !strcmp(value,"ERROR") || !strcmp(value,"NO-ANSWER") ||
              !strcmp(value,"POSSIBLE") || !strcmp(value,"CERT") || !strcmp(value,"CLOCK") || !strcmp(value,"TIMEOUT") ? AMBER :
              (!strcmp(value,"PASS") || !strcmp(value,"NONE")) ? MINT : ICE;
    text_at(s,310-text_width(value,scale),y+(scale==1?3:0),scale,color,value);
}

static const char *match(const char *wanted,const char *got)
{
    if (!strcmp(wanted,"-")) return "SKIP";
    if (!*got) return "WAIT";
    return strcmp(wanted,got) ? "FAIL":"PASS";
}

void draw_diag(Surface *s,const Links *links,const Diagnostics *d,const Listener *l,int page,int64_t now)
{
    static const char *titles[]={"IPV4 / DHCP","LOCAL TESTS","VLAN","LINK HEALTH","IPV6","OT HINTS","PROFILE","INTERNET"};
    header(s,links);
    const char *mode=!strcmp(d->mode,"development")?"DEV":!strcmp(d->mode,"active")?"ACTIVE":
                     !strcmp(d->mode,"silent")?"SILENT":"WAIT";
    text_at(s,10,48,2,MINT,titles[page]);
    text_at(s,310-text_width(mode,2),48,2,CYAN,mode);
    const Neighbor *a=lookup(&l->cache,LLDP,now),*b=lookup(&l->cache,CDP,now);
    char x[64]="", y[16]="", z[16]="";
    if (a && a->vlan) snprintf(y,sizeof(y),"%u",a->vlan);
    if (b && b->vlan) snprintf(z,sizeof(z),"%u",b->vlan);
    switch(page) {
    case ADDRESS:
        row(s,0,d->leased?"BOUND":"ADDRESS",*d->ip?d->ip:"REQUESTING");
        row(s,1,"MASK",d->mask);
        row(s,2,"GATEWAY",d->gateway);
        row(s,3,"DNS 1",d->dns[0]);
        row(s,4,"DNS 2",d->dns[1]);
        if (d->leased) snprintf(x,sizeof(x),"%u:%02u:%02u",d->lease/3600,d->lease/60%60,d->lease%60);
        row(s,5,"LEASE",x);
        break;
    case INTERNET:
        for (int i=0;i<2;i++) {
            const char *result="WAIT";
            if (*d->web) {
                result="NO REPLY";
                if (strcmp(d->ping_avg[i],"--")) {
                    snprintf(x,sizeof(x),"%s MS",d->ping_avg[i]);
                    result=x;
                } else if (!strcmp(d->ping_loss[i],"--")) result="ERROR";
            }
            row(s,i*2,i?"GOOGLE":"CLOUDFLARE",result);
            snprintf(x,sizeof(x),"%s PCT LOSS",d->ping_loss[i]);
            row(s,i*2+1,i?"8.8.8.8":"1.1.1.1",*d->web?x:"--");
        }
        row(s,4,"MS HTTPS",*d->web?d->web:"WAIT");
        row(s,5,"CAPTIVE PORTAL",*d->ncsi?d->ncsi:"WAIT");
        break;
    case CHECKS:
        row(s,0,"DHCP SERVER",d->leased?d->server:"");
        row(s,1,"GATEWAY",d->gateway);
        row(s,2,"ECHO",!d->probes?"OFF":!*d->loss?"WAIT":!strcmp(d->loss,"100")?"NO REPLY":
             !strcmp(d->loss,"--")?"UNKNOWN":"REPLY");
        if (*d->avg && strcmp(d->avg,"--")) snprintf(x,sizeof(x),"%s MS",d->avg);
        row(s,3,"MEAN RTT",x);
        row(s,4,"LOSS PCT",d->loss);
        row(s,5,"DNS PTR",d->probes?d->answer:"OFF");
        break;
    case VLAN:
        row(s,0,"LLDP PVID",y);
        row(s,1,"CDP NATIVE",z);
        for (int j=0;j<4;j++) {
            x[0]=0;
            if (l->seen[j]>now) snprintf(x,sizeof(x),"%u",l->tags[j]);
            row(s,j+2,j?"":"TAGS 120S",x);
        }
        break;
    case HEALTH:
        snprintf(x,sizeof(x),"%lld S",(long long)(now-d->since)); row(s,0,"STABLE",x);
        snprintf(x,sizeof(x),"%u",d->drops); row(s,1,"DROPS",x);
        snprintf(x,sizeof(x),"%.2f",d->rate); row(s,2,"ERRORS/S",d->rx<0||d->tx<0?"":x);
        row(s,3,"PAIR TEST","UNAVAILABLE");
        row(s,4,"CONFIG",d->source);
        row(s,5,"CAPTURE",l->handle?"ON":"RETRY");
        break;
    case IPV6:
        text_at(s,10,73,2,MUTED,l->ra_until>now?"RA PREFIX":"RA NOT SEEN");
        field(s,92,l->ra_until>now && *l->prefix?l->prefix:"--");
        text_at(s,10,128,2,MUTED,"SLAAC");
        field(s,147,*d->global?d->global:"--");
        text_at(s,10,183,2,MUTED,"DHCPV6");
        field(s,202,*d->dhcp6?d->dhcp6:d->v6 && d->selected?"WAIT":"OFF");
        break;
    case INDUSTRIAL: {
        const char *names[]={"PROFINET","ETHERCAT","GOOSE","TCP 502","ENIP PORTS"};
        for(int j=0;j<5;j++) row(s,j,names[j],l->ot[j]>now?"SEEN":"");
        snprintf(x,sizeof(x),"%u%s",l->sources,l->sources==16?"+":"");
        row(s,5,"SOURCES",x);
        break;
    }
    case POLICY:
        if (links->ports[links->active].mbps) snprintf(x,sizeof(x),"%u",links->ports[links->active].mbps);
        row(s,0,"SPEED",match(d->speed,x)); row(s,1,"EXPECT MBPS",d->speed);
        row(s,2,"VLAN",*y && *z && strcmp(y,z) && strcmp(d->vlan,"-")?"FAIL":match(d->vlan,*y?y:z));
        row(s,3,"EXPECT VLAN",d->vlan);
        row(s,4,"GATEWAY",match(d->router,d->gateway)); row(s,5,"EXPECT",d->router);
        break;
    }
}
