// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "graphics.h"
#include "phy.h"
#include "discovery.h"

enum Carrier { MISSING, DOWN, UP, DISABLED };
enum Setting { UNKNOWN, OFF, ON };
typedef struct {
    enum Carrier state;
    unsigned mbps;
    char mac[18];
    enum Setting full, autoneg;
    int64_t rx_errors, tx_errors, crc_errors, carrier_drops;
    Phy phy;
} Port;
#ifndef EG_VERSION
#define EG_VERSION "DEV"
#endif
typedef struct { Port ports[2]; int active; const char *boot; } Links;
const char *boot_source(const char *cmdline);
const char *boot_route(const char *cmdline);
void read_links(Links *links, int socket_fd);
void draw_links(Surface *, const Links *);
int select_port(const Links *prev, const Port now[2]);
void draw_neighbor(Surface *, const Links *, const Neighbor *);
