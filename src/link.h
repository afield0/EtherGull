// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "graphics.h"
#include "discovery.h"

enum Carrier { MISSING, DOWN, UP };
enum Setting { UNKNOWN, OFF, ON };
typedef struct {
    enum Carrier state;
    unsigned mbps;
    enum Setting full, autoneg;
    int64_t rx_errors, tx_errors;
} Port;
typedef struct { Port ports[2]; int active; } Links;
void read_links(Links *links, int socket_fd);
void draw_links(Surface *, const Links *);
int select_port(const Links *prev, const Port now[2]);
void draw_neighbor(Surface *, const Links *, const Neighbor *);
