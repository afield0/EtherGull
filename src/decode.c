// SPDX-License-Identifier: GPL-2.0-only
#include "discovery.h"
#include <arpa/inet.h>
#include <stdio.h>
#include <string.h>

static unsigned be16(const uint8_t *p)
{
    return (unsigned)p[0]*256 + p[1];
}

// Bound and sanitize untrusted strings before they reach the display or console.
static void string(char dst[96], const uint8_t *p, size_t len)
{
    size_t i = 0;
    while (i < 95 && i < len && p[i]) {
        dst[i] = p[i] >= 32 && p[i] <= 126 ? p[i] : '?';
        i++;
    }
    while (i && dst[i-1] == ' ') --i;
    dst[i] = 0;
}

static void identifier(char dst[96], const uint8_t *p, size_t len, int mac_type)
{
    if (p[0] == mac_type && len == 7)
        snprintf(dst, 96, "%02X:%02X:%02X:%02X:%02X:%02X", p[1],p[2],p[3],p[4],p[5],p[6]);
    else if (p[0] == mac_type+1 && len == 6 && p[1] == 1)
        inet_ntop(AF_INET, p+2, dst, 96);
    else if (p[0] == mac_type+1 && len == 18 && p[1] == 2)
        inet_ntop(AF_INET6, p+2, dst, 96);
    else
        string(dst, p+1, len-1);
}

static void address(Neighbor *n, const uint8_t *p, unsigned size, bool management)
{
    if (n->address[0] && (n->management > management ||
        (n->management == management && (size == 16 || !strchr(n->address, ':'))))) return;
    if (inet_ntop(size == 4 ? AF_INET : AF_INET6, p, n->address, sizeof(n->address)))
        n->management = management;
}

static bool lldp(const uint8_t *p, size_t left, Neighbor *n)
{
    unsigned required = 1;
    char chassis[96] = "";
    while (left >= 2) {
        unsigned type = p[0] >> 1, len = be16(p) & 511;
        p += 2;
        left -= 2;
        if (len > left) return false;
        if (required <= 3 || (type && type <= 3)) {
            if (type != required++) return false;
        }
        switch (type) {
        case 0:
            if (len || !chassis[0] || !n->port[0]) return false;
            if (!n->name[0]) strcpy(n->name, chassis);
            return true;
        case 1:
        case 2:
            if (len < 2 || len > 256 || !p[0] || p[0] > 7) return false;
            if (type == 1) identifier(chassis, p, len, 4);
            else identifier(n->port, p, len, 3);
            break;
        case 3:
            if (len != 2) return false;
            n->ttl = be16(p);
            break;
        case 5:
            string(n->name, p, len);
            break;
        case 8:
            // Address length includes the address family, followed by interface and OID.
            if (len < 8 || p[0] < 2 || 7u+p[0] > len || 7u+p[0]+p[6+p[0]] != len)
                return false;
            if ((p[1] == 1 && p[0] == 5) || (p[1] == 2 && p[0] == 17))
                address(n, p+2, p[0]-1, true);
            break;
        case 127:
            if (len == 6 && !memcmp(p, "\x00\x80\xc2\x01", 4))
                n->vlan = be16(p+4);
            break;
        }
        p += len;
        left -= len;
    }
    return false; // Missing end TLV
}

static bool cdp_addresses(const uint8_t *p, size_t left, Neighbor *n, bool management)
{
    if (left < 4 || be16(p)) return false;
    unsigned count = be16(p+2);
    p += 4;
    left -= 4;
    while (count--) {
        if (left < 4 || 4u+p[1] > left) return false;
        unsigned size = be16(p+2+p[1]), header = 4+p[1];
        if (size > left-header) return false;
        if (p[0] == 1 && p[1] == 1 && p[2] == 0xcc && size == 4)
            address(n, p+header, size, management);
        if (p[0] == 2 && p[1] == 8 && !memcmp(p+2, "\xaa\xaa\x03\0\0\0\x86\xdd",8) && size == 16)
            address(n, p+header, size, management);
        p += header + size;
        left -= header + size;
    }
    return !left;
}

static bool checksum_ok(const uint8_t *p, size_t len)
{
    unsigned sum = 0;
    while (len >= 2) {
        sum += be16(p);
        p += 2;
        len -= 2;
    }
    if (!len) return sum % 65535 == 0;
    // CDP implementations differ in how they pad an odd final octet.
    return (sum + 256u * *p) % 65535 == 0 || (sum + *p) % 65535 == 0 ||
           (*p >= 128 && (sum + 0xff00u + *p - 1) % 65535 == 0);
}

static bool cdp(const uint8_t *p, size_t left, Neighbor *n)
{
    if (left < 4 || (p[0] != 1 && p[0] != 2) || !checksum_ok(p,left)) return false;
    n->protocol = CDP;
    n->ttl = p[1];
    p += 4;
    left -= 4;
    while (left) {
        if (left < 4) return false;
        unsigned type = be16(p), size = be16(p+2);
        if (size < 4 || size > left) return false;
        unsigned len = size-4;
        const uint8_t *v = p+4;
        switch (type) {
        case 1: string(n->name, v, len); break;
        case 3: string(n->port, v, len); break;
        case 2:
        case 22:
            if (!cdp_addresses(v, len, n, type == 22)) return false;
            break;
        case 10:
            if (len != 2) return false;
            n->vlan = be16(v);
            break;
        }
        left -= size;
        p += size;
    }
    return n->name[0] && n->port[0];
}

bool decode_neighbor(const uint8_t *data, size_t length, Neighbor *out)
{
    if (length < 14) return false;
    Neighbor n = {0};
    memcpy(n.source, data+6, 6);
    const uint8_t *p = data+14;
    size_t left = length-14;
    unsigned type = be16(data+12);
    for (int i=0; i<2 && (type==0x8100 || type==0x88a8); ++i) {
        if (left < 4) return false;
        type = be16(p+2);
        p += 4;
        left -= 4;
    }
    if (type == 0x88cc && !memcmp(data, "\x01\x80\xc2\0\0",5) &&
        (data[5]==14 || data[5]==3 || data[5]==0)) {
        if (!lldp(p,left,&n)) return false;
    } else if (type <= 1500 && type <= left && type >= 12 &&
               !memcmp(data, "\x01\0\x0c\xcc\xcc\xcc",6) &&
               !memcmp(p,"\xaa\xaa\x03\0\0\x0c\x20\0",8)) {
        if (!cdp(p+8,type-8,&n)) return false;
    } else return false;
    if (n.vlan > 4094) n.vlan = 0;
    *out = n;
    return true;
}

void remember(Neighbors *cache, const Neighbor *ad, int64_t now)
{
    enum Protocol k = ad->protocol;
    if (!ad->ttl && memcmp(cache->entry[k].source, ad->source, 6)) return;
    cache->entry[k] = *ad;
    cache->expires[k] = now + ad->ttl;
}

const Neighbor *lookup(const Neighbors *cache, enum Protocol proto, int64_t now)
{
    return cache->expires[proto] > now ? &cache->entry[proto] : NULL;
}


// Classify only incoming frames. Bound all caches and retain no payload.
void observe(Listener *l, const uint8_t *data, size_t len, int64_t now)
{
    if (len < 14) return;
    unsigned type = be16(data+12);
    const uint8_t *p = data+14;
    len -= 14;
    for (int n=0; n<2 && (type==0x8100 || type==0x88a8); ++n) {
        if (len < 4) return;
        unsigned tag = be16(p) & 4095;
        if (tag && tag<4095) {
            int slot=0;
            for (int j=0;j<4;j++) {
                if (l->tags[j]==tag) { slot=j; break; }
                if (l->seen[j]<l->seen[slot]) slot=j;
            }
            l->tags[slot]=tag;
            l->seen[slot]=now+120;
        }
        type=be16(p+2);
        p+=4;
        len-=4;
    }
    if (type==0x86dd && len>=56 && p[0]>>4==6 && p[6]==58 && p[7]==255 &&
        p[8]==0xfe && (p[9]&0xc0)==0x80 && p[40]==134 && !p[41]) {
        unsigned payload=be16(p+4);
        if (payload<16 || payload>len-40) return;
        l->ra_until=now+be16(p+46);
        l->prefix[0]=0;
        for (unsigned i=56; i+2<=40+payload;) {
            unsigned size=8*p[i+1];
            if (!size || size>40+payload-i) break;
            if (p[i]==3 && size==32 && p[i+2]<=128) {
                char addr[INET6_ADDRSTRLEN];
                if (inet_ntop(AF_INET6,p+i+16,addr,sizeof(addr)))
                    snprintf(l->prefix,sizeof(l->prefix),"%.42s/%u",addr,p[i+2]);
                break;
            }
            i+=size;
        }
    }
    int kind=type==0x8892?0:type==0x88a4?1:type==0x88b8?2:-1;
    if (type==0x0800 && len>=20 && p[0]>>4==4 && !(be16(p+6)&0x1fff)) {
        unsigned off=(p[0]&15)*4;
        if (off<20 || off+4>len || be16(p+2)<off+4) return;
        for (unsigned i=off;i<off+4;i+=2) {
            unsigned port=be16(p+i);
            if (p[9]==6 && port==502) kind=3;
            if ((p[9]==17 && port==2222) || ((p[9]==6 || p[9]==17) && port==44818)) kind=4;
        }
    }
    if (kind<0) return;
    l->ot[kind]=now+120;
    for (unsigned i=0;i<l->sources;i++) if (!memcmp(l->mac[i],data+6,6)) return;
    if (l->sources<16) memcpy(l->mac[l->sources++],data+6,6);
}
