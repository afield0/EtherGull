// SPDX-License-Identifier: GPL-2.0-only
// FEL-only W25N02KV update helper. Only volatile SR1 changes, no spare data writes.
// The host supplies the exact expected block and a checked 64 KiB image.
#include "selection.h"
#define BOOT0_SIZE 65536u
#define BLOCK_BYTES 131072u
#define REQUEST_BASE 0x440e2fc0
#define EXPECTED ((const u8 *)0x44400000)
#define DESIRED ((const u8 *)0x44420000)
#define COMMIT 0x45475752u
#define CHECK_ONLY 0x45475453u

static int ready(void)
{
    u8 status;
    for (u32 i=0; i<5000; i++) {
        if (!feature(0xc0,&status)) return 0;
        if (!(status&1)) return !(status&0x0e);
    }
    return 0;
}

static int enable_write(void)
{
    u8 status;
    return ready() && transfer((u8[]){6},1,0,0) &&
           feature(0xc0,&status) && (status&15)==2;
}

static int matches(u32 slot, const u8 *image, u32 size, u8 *scratch)
{
    for (u32 p=0; p<64; p++) {
        u8 status;
        if (page_read(slot*64+p,scratch) || !feature(0xc0,&status) ||
            (status&0x3f) || scratch[2048]!=255) return 0;
        for (u32 j=0; j<2048; j++) {
            u32 offset=p*2048+j;
            if (scratch[j]!=(offset<size ? image[offset] : 255)) return 0;
        }
    }
    return 1;
}

static int program(u32 slot)
{
    if (slot>1 || !enable_write() ||
        !transfer((u8[]){0xd8,0,0,slot*64},4,0,0) || !ready()) return 0;
    for (u32 page=0; page<32; page++) {
        if (!enable_write()) return 0;
        // One program execute per page. Fill the cache in FIFO-sized pieces.
        for (u32 col=0; col<2048; col+=32) {
            u8 packet[35];
            packet[0]=col ? 0x84 : 2; packet[1]=col>>8; packet[2]=col;
            for (u32 i=0; i<32; i++) packet[i+3]=DESIRED[page*2048+col+i];
            if (!transfer(packet,sizeof(packet),0,0)) return 0;
        }
        if (!transfer((u8[]){0x10,0,0,slot*64+page},4,0,0) || !ready()) return 0;
    }
    return 1;
}

// W25N02KV SR1 only. Keep upper half protected during the one-block
// transaction. Never touch the configuration/OTP register or SRP bits.
static int protection(u8 value)
{
    u8 actual;
    return transfer((u8[]){0x1f,0xa0,value},3,0,0) &&
           feature(0xa0,&actual) && actual==value;
}

static int boot0_request(u8 *data)
{
    volatile u32 *box=(volatile u32 *)REQUEST_BASE;
    u32 action=box[0], slot=box[1];
    box[0]=0; // consume even a refused request
    int cold=data[5]==0x7c && data[6]==0x19;
    if (data[0]!=0xef || data[1]!=0xaa || data[2]!=0x22 ||
        (!cold && (data[5] || data[6]!=0x18)) || (data[7]&15) || REG(0x44000bfc)!=0x45470500) return 10;
    if ((action!=CHECK_ONLY && action!=COMMIT) || slot>1 || box[2]!=~slot ||
        box[3]!=~action || box[4]!=~ubi_crc(EXPECTED,BLOCK_BYTES) ||
        box[5]!=~ubi_crc(DESIRED,BOOT0_SIZE)) return 11;
    const u32 *hdr=(const u32 *)DESIRED;
    if (hdr[1]!=0x4e4f4765 || hdr[2]!=0x3054422e || hdr[4]!=BOOT0_SIZE ||
        hdr[5]!=48 || hdr[8]!=0x40000) return 12;
    u32 sum=0x5f0a6c39;
    for (u32 i=0; i<BOOT0_SIZE/4; i++) if (i!=3) sum+=hdr[i];
    if (sum!=hdr[3]) return 13;
    if (!matches(slot,EXPECTED,BLOCK_BYTES,data+8)) return 14;
    if (action==CHECK_ONLY) return 0;
    int written=(!cold || protection(0x48)) && program(slot);
    if (!written) {
        u8 status;
        if (feature(0xc0,&status) && !(status&1)) transfer((u8[]){4},1,0,0);
    }
    if (cold && !protection(0x7c)) return 17;
    if (!written) return 15;
    return matches(slot,DESIRED,BOOT0_SIZE,data+8) ? 0 : 16;
}
