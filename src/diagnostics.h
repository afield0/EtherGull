// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "link.h"
enum { ADDRESS, CHECKS, VLAN, HEALTH, IPV6, INDUSTRIAL, POLICY, INTERNET, SYSTEM, DIAG_COUNT };
enum { LINK_PAGE=-1, LLDP_PAGE=-2, CDP_PAGE=-3, PAGE_COUNT=DIAG_COUNT+3 };
typedef struct { int page; int64_t end_ms; } Rotation;
typedef struct {
    unsigned char seconds[PAGE_COUNT];
    char mode[16], source[12], gateway[16], dns[2][16], ip[16], mask[16], server[16];
    char loss[12], avg[16], answer[16], global[46], dhcp6[46];
    char speed[8], vlan[8], router[16];
    char ping_loss[2][12], ping_avg[2][16], ncsi[16], web[16];
    bool internet, temperatures;
    int cpu_mc, ddr_mc;
    unsigned lease, drops;
    int64_t since, sample, rx, tx;
    double rate;
    bool selected, probes, v6, up, leased;
} Diagnostics;
void screen_times(Diagnostics *, const char *);
int rotate_page(Rotation *, const Diagnostics *, const Listener *, int64_t, bool);
void read_diag(Diagnostics *, const Links *, int64_t);
void draw_diag(Surface *, const Links *, const Diagnostics *, const Listener *, int, int64_t);
