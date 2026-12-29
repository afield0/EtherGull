// SPDX-License-Identifier: GPL-2.0-only
#include "../src/discovery.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t lldp[] = {
    1,128,194,0,0,14, 2,1,2,3,4,5, 0x88,0xcc,
    2,7,4,2,1,2,3,4,5, 4,5,5,'G','i','/','7', 6,2,0,120,
    10,5,'s','w','-','0','1', 16,12,5,1,192,0,2,10,2,0,0,0,1,0,
    254,6,0,128,194,1,0,42, 0,0
};

static uint8_t cdp[] = {
    1,0,12,204,204,204, 2,1,2,3,4,5, 0,0,
    0xaa,0xaa,3,0,0,12,32,0, 2,180,0,0,
    0,1,0,8,'c','o','r','e', 0,3,0,9,'G','i','0','/','2',
    0,10,0,6,0,77, 0,22,0,17,0,0,0,1,1,1,204,0,4,192,0,2,11
};

static void truncated(const uint8_t *data, size_t size)
{
    Neighbor n;
    for (size_t i = 0; i < size; ++i) assert(!decode_neighbor(data, i, &n));
}

int main(void)
{
    Neighbors cache = {0};
    Neighbor a, b;
    truncated(lldp, sizeof(lldp));
    assert(decode_neighbor(lldp, sizeof(lldp), &a));
    assert(a.protocol == LLDP && a.ttl == 120 && a.vlan == 42 && a.management);
    assert(!strcmp(a.name,"sw-01") && !strcmp(a.port,"Gi/7") && !strcmp(a.address,"192.0.2.10"));
    remember(&cache, &a, 5);
    assert(lookup(&cache, LLDP, 124) && !lookup(&cache, LLDP, 125));
    a.ttl = 0;
    remember(&cache, &a, 6);
    assert(!lookup(&cache, LLDP, 6));
    uint8_t tagged[sizeof(lldp)+8];
    memcpy(tagged, lldp, 12);
    memcpy(tagged+12, "\x88\xa8\0\1\x81\0\0\2", 8);
    memcpy(tagged+20, lldp+12, sizeof(lldp)-12);
    assert(decode_neighbor(tagged, sizeof(tagged), &b) && b.vlan == 42);
    lldp[15] = 255;
    assert(!decode_neighbor(lldp, sizeof(lldp), &b));
    lldp[15] = 7;
    lldp[23] = 6;
    assert(!decode_neighbor(lldp, sizeof(lldp), &b));
    lldp[23] = 4;
    cdp[13] = sizeof(cdp)-14;
    unsigned sum = 0;
    for (size_t i = 22; i < sizeof(cdp); i+=2) sum += 256*cdp[i]+cdp[i+1];
    unsigned check = 65535-sum%65535;
    cdp[24] = check >> 8;
    cdp[25] = check;
    truncated(cdp, sizeof(cdp));
    assert(decode_neighbor(cdp, sizeof(cdp), &b));
    assert(b.protocol == CDP && b.ttl == 180 && b.vlan == 77 && b.management);
    assert(!strcmp(b.name,"core") && !strcmp(b.port,"Gi0/2") && !strcmp(b.address,"192.0.2.11"));
    cdp[26] ^= 1;
    assert(!decode_neighbor(cdp, sizeof(cdp), &b));
    // Mutate each byte in a valid LLDP packet under host sanitizers.
    for (size_t i=0; i<sizeof(lldp); ++i) {
        uint8_t saved = lldp[i];
        for (unsigned j=0; j<256; j++) {
            lldp[i] = j;
            decode_neighbor(lldp, sizeof(lldp), &b);
        }
        lldp[i] = saved;
    }
    puts("LLDP/CDP parsing, VLAN tags, expiry, withdrawal and invalid frames OK");
}
