// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum Protocol { LLDP, CDP, PROTOCOLS };
typedef struct {
    enum Protocol protocol;
    uint8_t source[6];
    char name[96], port[96], address[46];
    unsigned vlan, ttl;
    bool management;
} Neighbor;

typedef struct {
    Neighbor entry[PROTOCOLS];
    int64_t expires[PROTOCOLS];
} Neighbors;

bool decode_neighbor(const uint8_t *data, size_t length, Neighbor *out);
void remember(Neighbors *cache, const Neighbor *ad, int64_t now);
const Neighbor *lookup(const Neighbors *cache, enum Protocol proto, int64_t now);

typedef struct {
    Neighbors cache;
    unsigned tags[4], sources;
    uint8_t mac[16][6];
    int64_t seen[4], ot[5], ra_until;
    char prefix[48];
    struct pcap *handle;
    int64_t retry;
} Listener;
void update_listener(Listener *l, int port, bool up, int64_t now);
void close_listener(Listener *l);
void observe(Listener *, const uint8_t *, size_t, int64_t);
