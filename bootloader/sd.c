// SPDX-License-Identifier: GPL-2.0-only
// T153 SDHC, polled FIFO. Combined loader also supports four-bit reads.
// No media writes. The caller must verify the staged files before bootz.
#include "uart.h"
typedef unsigned int u32;
typedef unsigned char u8;
#define REG(a) (*(volatile u32 *)(a))
#define SD(off) REG(0x04020000 + (off))
#define START (1u << 31)
#define RESPONSE (1u << 6)
#define R1 (RESPONSE | (1u << 8))
#define ERR 0xbbc2u

static void pause_bus(void)
{
    for (volatile u32 i=0; i<50000; ++i) {}
}

static int cleared(volatile u32 *reg, u32 mask)
{
    for (u32 t=1000000; t; --t)
        if (!(*reg & mask)) return 1;
    return 0;
}

static int clock_update(u32 value)
{
    SD(4) = START | value; // Mask DAT0 during update.
    SD(0x18) = START | (1<<21) | (1<<13);
    if (!cleared(&SD(0x18), START)) return 0;
    SD(4) = value;
    return 1;
}

static int command(u32 cmd, u32 arg)
{
    SD(0x38) = ~0u;
    SD(0x1c) = arg;
    SD(0x18) = START | cmd;
    for (u32 t=1000000; t; --t) {
        u32 flags = SD(0x38);
        if (flags & ERR) return 0;
        if (flags & 4) return 1;
    }
    return 0;
}

#ifdef NAND_BOOT
static __attribute__((noinline)) int init(int wide)
#else
static __attribute__((noinline)) int init(void)
#endif
{
    // PF0..5, SMHC0. Keep card detect and all other peripherals intact.
    REG(0x03604330) = (REG(0x03604330) & ~0xfffu) | 0x455;
    REG(0x03604300) = (REG(0x03604300) & 0xff000000) | 0x222222;
    REG(0x020025c0) |= 1<<5;
    REG(0x02002d0c) = 1;
    REG(0x02002d00) = START | 29; // 24 MHz / 30 / 2
    pause_bus();
    REG(0x02002d0c) = 0x10001;
    pause_bus();
    SD(0) = 7;
    if (!cleared(&SD(0),7)) return 1;
    SD(0) = START; // CPU FIFO access
    SD(8) = ~0u;
    SD(0xc) = 0;
    SD(0x5c) |= START;
    if (!clock_update(1<<16)) return 2;
    pause_bus();
    if (!command(1<<15,0)) return 3;
    if (!command(8|R1,0x1aa) || SD(0x20)!=0x1aa) return 4;
    for (u32 i=0;;i++) {
        if (i==1500 || !command(55|R1,0) ||
            !command(41|RESPONSE,0x40ff8000)) return 5;
        if (SD(0x20) & START) break;
        pause_bus();
    }
    if (!(SD(0x20) & (1<<30))) return 6;
    if (!command(2|R1|128,0) || !command(3|R1,0)) return 7;
    u32 rca = SD(0x20) & 0xffff0000;
    if (!rca || !command(7|R1,rca)) return 8;
    if (!cleared(&SD(0x3c),1<<9) || !clock_update(0)) return 9;
#if defined(LAB_CARD) && !defined(SD_BASELINE)
    // Default-speed SDHC allows 25 MHz. PERI0 400 MHz / 8 / 2.
    // Keep the one-bit retry on the original 24 MHz oscillator / 2.
    REG(0x02002d00) = wide ? START | (1u<<24) | 7 : START;
#else
    REG(0x02002d00) = START;
#endif
    pause_bus();
#if defined(LAB_CARD) && !defined(SD_BASELINE)
    if (!clock_update(1<<16)) return 11; // also retry a failed rate switch
#else
    if (!clock_update(1<<16)) return 10;
#endif
#ifdef NAND_BOOT
    if (wide) {
        if (!command(55|R1,rca) || !(SD(0x20)&32) ||
            !command(6|R1,2) || (SD(0x20)&0xfdffe008)) return 11;
        SD(0xc)=1;
    }
#endif
    return 0;
}

static int sectors(u32 lba, u32 *dest, u32 blocks)
{
    SD(0x10)=512;
    SD(0x14)=blocks*512;
    // CMD18 with automatic CMD12 for consecutive sectors in one cluster.
    u32 op=blocks==1 ? 17 : 18|(1<<12);
    if (!command(op|R1|(1<<9)|(1<<13),lba)) return 0;
    for (u32 i=0; i<128*blocks; i++) {
        if (!cleared(&SD(0x3c),4)) return 0;
        dest[i]=SD(0x200);
    }
    for (u32 t=1000000; t; --t) {
        u32 flags=SD(0x38);
        if (flags & ERR) return 0;
        if (flags & (blocks==1 ? 8 : 1<<14)) return 1;
    }
    return 0;
}

static int sector(u32 lba, u32 *dest)
{
    return sectors(lba,dest,1);
}

// FAT32 first MBR partition. Read short names and follow cluster chains,
// including fragmented files. File destinations are fixed, sector-aligned
// RAM windows. No card data is interpreted as executable script.
struct volume {
    u32 fat, data, clusters, spc, root;
};

static u32 le16(const u8 *p)
{
    return p[0] | (u32)p[1]<<8;
}

static u32 le32(const u8 *p)
{
    return le16(p) | le16(p+2)<<16;
}

static int mount(struct volume *v)
{
    u32 buf[128];
    u8 *b=(u8 *)buf;
    if (!sector(0,buf) || le16(b+510)!=0xaa55 ||
        (b[450]!=12 && b[450]!=11)) return 0;
    u32 start=le32(b+454), size=le32(b+458);
    if (!start || size>~start || !sector(start,buf) ||
        le16(b+510)!=0xaa55 || le16(b+11)!=512 || le16(b+17)) return 0;
    u32 reserved=le16(b+14), copies=b[16], length=le32(b+36), total=le32(b+32);
    v->spc=b[13];
    if (!v->spc || v->spc>128 || (v->spc & (v->spc-1)) ||
        !reserved || !copies || copies>2 || !length || length>0x200000 ||
        total>size || total<=reserved+copies*length) return 0;
    v->fat=start+reserved;
    v->data=v->fat+copies*length;
    v->root=le32(b+44);
    v->clusters=(start+total-v->data)/v->spc;
    return v->clusters>=65525 && v->clusters<=length*128-2;
}

static int valid(const struct volume *v, u32 cluster)
{
    return cluster-2 < v->clusters && cluster<0xffffff0;
}

static u32 next(const struct volume *v, u32 cluster)
{
    u32 buf[128];
    if (!sector(v->fat+cluster/128,buf)) return 0;
    return buf[cluster%128] & 0xfffffff;
}

static u32 block(const struct volume *v, u32 cluster)
{
    return v->data+(cluster-2)*v->spc;
}

static u32 find(const struct volume *v, const char *name, u32 *size)
{
    u32 buf[128], c=v->root;
    // Limit root scans even on a corrupt or cyclic directory chain.
    for (u32 n=0; n<32 && valid(v,c); n++,c=next(v,c)) {
        for (u32 j=0; j<v->spc; ++j) {
            if (!sector(block(v,c)+j,buf)) return 0;
            for (u32 i=0; i<512; i+=32) {
                const u8 *p=(u8 *)buf+i;
                if (!*p) return 0;
                if (*p==0xe5 || (p[11]&0x18)) continue;
                u32 k=0;
                while (k<11 && p[k]==name[k]) ++k;
                if (k!=11) continue;
                *size=le32(p+28);
                return le16(p+26) | le16(p+20)<<16;
            }
        }
    }
    return 0;
}

static int load(const struct volume *v, const char *name, u32 *dest, u32 limit, int multi)
{
    u32 size=0, c=find(v,name,&size);
    if (!size || size>limit) return 0;
    u32 left=(size+511)/512;
    while (left && valid(v,c)) {
        if (multi) {
            u32 count=left<v->spc ? left : v->spc;
#if defined(LAB_CARD) && !defined(SD_BASELINE)
            // Extend CMD18 only over confirmed consecutive FAT entries.
            // Stop at the FAT sector boundary, EOF or a 64 KiB transfer.
            u32 fat[128], last=c;
            if (!sector(v->fat+c/128,fat)) return 0;
            u32 after=fat[c%128]&0xfffffff;
            while (count<left && count+v->spc<=128 && last%128!=127 &&
                   after==last+1 && valid(v,after)) {
                last=after;
                count+=left-count<v->spc ? left-count : v->spc;
                after=fat[last%128]&0xfffffff;
            }
#endif
            if (!sectors(block(v,c),dest,count)) return 0;
            dest+=128*count;
            left-=count;
#if defined(LAB_CARD) && !defined(SD_BASELINE)
            c=after;
            continue;
#endif
        } else for (u32 i=0; i<v->spc && left; ++i) {
            if (!sector(block(v,c)+i,dest)) return 0;
            dest+=128;
            --left;
        }
        c=next(v,c);
    }
    return !left && c>=0xffffff8 ? (int)size : 0;
}

#ifdef NAND_BOOT
#include "selection.h"
#ifdef E907_SPLASH
#define SD_PAYLOAD "EGSPLASHBIN"
#elif defined(LAB_CARD)
#define SD_PAYLOAD "EGLAB   BIN"
#else
#define SD_PAYLOAD "EGDEV   BIN"
#endif
int sd_override(byte *dest)
{
    struct volume v;
    int rc=init(1);
    if (rc && rc<11) return 0;
    if (!rc && mount(&v)) {
#if defined(DDR_SELECTOR) && defined(SD_ONLY)
        uart_puts("SD mounted\r\n");
#endif
        int n=load(&v,SD_PAYLOAD,(u32 *)dest,CAPACITY,1);
        if (n) return n;
    }
    // Reset both host and card before retrying with single-sector CMD17.
    if (init(0) || !mount(&v)) return 0;
#if defined(DDR_SELECTOR) && defined(SD_ONLY)
    uart_puts("SD mounted\r\n");
#endif
    uart_puts("SD one-bit retry\r\n");
    return load(&v,SD_PAYLOAD,(u32 *)dest,CAPACITY,0);
}
#else
#ifdef FEL_REHEARSAL
#define TREE "FELSD   DTB"
#elif defined(DIRECT_BOOT)
#define TREE "LINUX   DTB"
#else
#define TREE "LUME    DTB"
__attribute__((section(".entry")))
#endif
int sd_main(void)
{
    int rc=init();
    if (rc) return rc;
    uart_puts("SDHC selected\r\n");
    struct volume v;
    if (!mount(&v)) return 11;
    u32 *dt=(u32 *)0x43000000, *kernel=(u32 *)0x43100000;
    u32 bytes=load(&v,TREE,dt,0x40000,0);
    if (bytes<40 || dt[0]!=0xedfe0dd0 || __builtin_bswap32(dt[1])!=bytes) return 12;
    uart_puts(TREE " loaded\r\n");
    bytes=load(&v,"ZIMAGE     ",kernel,0xb00000,0);
    if (bytes<48 || kernel[9]!=0x016f2818 || kernel[10] || kernel[11]!=bytes) return 13;
    uart_puts("zImage loaded\r\n");
    return 0;
}
#endif
