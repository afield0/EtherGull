// SPDX-License-Identifier: GPL-2.0-only
#include "link.h"
#include <linux/ethtool.h>
#include <linux/sockios.h>
#include <net/if.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <sys/ioctl.h>

static int64_t value(int port, const char *key)
{
    char path[96];
    snprintf(path, sizeof(path), "/sys/class/net/eth%d/%s", port, key);
    FILE *f = fopen(path, "r");
    if (!f) return -1;
    long long n;
    int ok = fscanf(f, "%lld", &n);
    fclose(f);
    return ok == 1 ? n : -1;
}

static Port sample(int i, int fd)
{
    int carrier = value(i, "carrier");
    Port p = {
        .state = carrier == 1 ? UP : carrier == 0 ? DOWN : MISSING,
        .rx_errors = value(i, "statistics/rx_errors"),
        .tx_errors = value(i, "statistics/tx_errors"),
        .crc_errors = value(i, "statistics/rx_crc_errors"),
        .carrier_drops = value(i, "carrier_down_count"),
    };
    struct ethtool_cmd cmd = {.cmd = ETHTOOL_GSET};
    struct ifreq req = {0};
    snprintf(req.ifr_name, sizeof(req.ifr_name), "eth%d", i);
    // Query both local interfaces, including an unplugged or down port.
    if (!ioctl(fd, SIOCGIFHWADDR, &req)) {
        const unsigned char *a = (const unsigned char *)req.ifr_hwaddr.sa_data;
        snprintf(p.mac, sizeof(p.mac), "%02X:%02X:%02X:%02X:%02X:%02X",
                 a[0], a[1], a[2], a[3], a[4], a[5]);
    }
    if (!access(i ? "/run/eg-eth1.disabled" : "/run/eg-eth0.disabled", F_OK)) {
        p.state = DISABLED;
        return p;
    }
    if (p.state == MISSING) return p;
    req.ifr_data = (void *)&cmd;
    if (!ioctl(fd, SIOCETHTOOL, &req)) {
        p.autoneg = cmd.autoneg == AUTONEG_ENABLE ? ON : OFF;
        if (p.state == UP) {
            unsigned speed = ethtool_cmd_speed(&cmd);
            if (speed != (unsigned)SPEED_UNKNOWN) p.mbps = speed;
            if (cmd.duplex == DUPLEX_FULL) p.full = ON;
            if (cmd.duplex == DUPLEX_HALF) p.full = OFF;
        }
    }
    if (p.state == UP && !p.mbps) {
        int64_t speed = value(i, "speed");
        if (speed > 0 && speed <= 1000) p.mbps = speed;
    }
    if (p.state == UP && p.mbps == 1000)
        read_phy(fd, req.ifr_name, p.mbps, &p.phy);
    return p;
}

// Follow a new connection, retaining focus if both ports stay up or go down.
int select_port(const Links *prev, const Port now[2])
{
    int current = prev->active, other = current ^ 1;
    if (now[current].state == DISABLED && now[other].state != DISABLED) return other;
    if (now[other].state == DISABLED) return current;
    if (now[current].state == UP && prev->ports[current].state != UP) return current;
    if (now[other].state == UP &&
        (prev->ports[other].state != UP || now[current].state != UP)) return other;
    if (now[current].state == MISSING && now[other].state != MISSING) return other;
    return current;
}

void read_links(Links *links, int fd)
{
    Port ports[2] = {sample(0, fd), sample(1, fd)};
    links->active = select_port(links, ports);
    // Keep the displayed port aligned with DHCP while both links are up.
    if (ports[0].state == UP && ports[1].state == UP) {
        FILE *f = fopen("/run/eg-port", "r");
        if (f) {
            char name[8];
            if (fgets(name, sizeof(name), f)) {
                if (!strcmp(name, "eth0\n")) links->active = 0;
                if (!strcmp(name, "eth1\n")) links->active = 1;
            }
            fclose(f);
        }
    }
    links->ports[0] = ports[0];
    links->ports[1] = ports[1];
}
