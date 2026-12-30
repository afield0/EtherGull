// SPDX-License-Identifier: GPL-2.0-only
// Bench layout only. No writes, no UBI recovery or volume updates.
#include "selection.h"
#if defined(NAND_BENCH) || defined(DDR_SELECTOR)
#include "uart.h"
#endif

static word little(const byte *p)
{
    return p[0] | (word)p[1]<<8 | (word)p[2]<<16 | (word)p[3]<<24;
}

static word big(const byte *p)
{
    return __builtin_bswap32(little(p));
}

// UBI uses the running CRC. EG01 uses the final complement, like zlib.
static __attribute__((noinline)) word image_crc(const byte *p, word n)
{
    word table[256];
    for (word i=0; i<256; ++i) {
        word c=i;
        for (int bit=0; bit<8; ++bit) c=(c>>1) ^ ((0u-(c&1)) & 0xedb88320);
        table[i]=c;
    }
    word c=~0u;
    while (n--) c=(c>>8)^table[(c^*p++)&255];
    return c;
}

word ubi_crc(const byte *p, word n)
{
    // Keep UBI headers cheap and amortize a byte table over larger images.
    if (n>=4096) return image_crc(p,n);
    word table[16];
    for (word i=0; i<16; ++i) {
        word c=i;
        for (int bit=0; bit<4; ++bit) c=(c>>1) ^ ((0u-(c&1)) & 0xedb88320);
        table[i]=c;
    }
    word c=~0u;
    while (n--) {
        c ^= *p++;
        c=(c>>4)^table[c&15];
        c=(c>>4)^table[c&15];
    }
    return c;
}

// Destinations are aligned RAM windows. EG01 kernel offsets may be unaligned.
void copy_image(byte *dest, const byte *src, word size)
{
    typedef word alias_word __attribute__((may_alias));
    alias_word *out=(alias_word *)dest;
    word i=0;
    if ((__UINTPTR_TYPE__)src & 3) {
        for (; i+4<=size; i+=4) out[i/4]=little(src+i);
    } else {
        const alias_word *in=(const alias_word *)src;
        for (; i+4<=size; i+=4) out[i/4]=in[i/4];
    }
    for (; i<size; ++i) dest[i]=src[i];
}

static word length(const byte *p, word route)
{
    if (little(p)!=0x31304745 || little(p+8)!=route) return 0;
    word dt=little(p+12), k=little(p+16);
    if (dt<40 || dt>0x40000 || k<48 || k>CAPACITY-20-dt) return 0;
    return 20+dt+k;
}

static int unpack(const byte *p, int n, word route, byte *tree, byte *kernel)
{
    if (n<20 || length(p,route)!=(word)n || ~ubi_crc(p+8,n-8)!=little(p+4)) return 0;
    word dt=little(p+12), k=little(p+16);
    const byte *t=p+20, *z=t+dt;
    if (big(t)!=0xd00dfeed || big(t+4)!=dt || little(z+36)!=0x016f2818 ||
        little(z+40) || little(z+44)!=k) return 0;
    for (word i=0; i<dt; ++i) tree[i]=t[i];
    copy_image(kernel,z,k);
    return 1;
}

int select_kernel(byte *scratch, byte *tree, byte *kernel)
{
    int n=sd_override(scratch);
#if defined(DDR_SELECTOR) && defined(SD_ONLY)
    if (n>0) uart_puts("SD payload read\r\n");
#endif
    if (unpack(scratch,n,SD_DEV,tree,kernel)) return SD_DEV;
#ifndef SD_ONLY
    n=nand_bundle(scratch);
#ifdef DDR_SELECTOR
    if (n>0) uart_puts("NAND payload read\r\n");
#endif
    if (unpack(scratch,n,INSTALLED,tree,kernel)) return INSTALLED;
#ifdef PINNED_ANDROID
    if (n>0 && android_unpack(scratch,n,tree,kernel)) return INSTALLED;
#endif
#endif
    return 0;
}

// sys starts after 57 eraseblocks. Only read dynamic volume 4 (boot).
// Refuse ambiguous mappings. A UBI attach in recovery must resolve those.
int scan_ubi(unsigned short *map, byte *buf, read_page page, word start, word end)
{
    if (start<57 || end>2048 || start>=end) return 0;
    for (word block=start; block<end; ++block) {
        word first=block*64;
        if (page(first,buf) || buf[2048]!=255 || big(buf)!=0x55424923 ||
            buf[4]!=1 || big(buf+16)!=2048 || big(buf+20)!=4096 ||
            ubi_crc(buf,60)!=big(buf+60)) continue;
        if (page(first+1,buf) || buf[2048]!=255 || big(buf)!=0x55424921 ||
            buf[4]!=1 || big(buf+8)!=4 || ubi_crc(buf,60)!=big(buf+60)) continue;
        word index=big(buf+12);
        if (buf[5]!=1 || index>=BLOCKS || map[index] || big(buf+28)) return 0;
        map[index]=block;
    }
    return 1;
}

int read_ubi(byte *dest, int (*page)(word, byte *))
{
    unsigned short map[BLOCKS];
    for (word i=0; i<BLOCKS; ++i) map[i]=0;
    // Scratch includes an extra SPI page with its spare area.
    byte *buf=dest+CAPACITY;
    if (!scan_ubi(map,buf,page,57,2048)) return 0;
#ifdef NAND_BENCH
    uart_puts("NAND mapped\r\n");
#endif
    word total=CAPACITY;
    for (word off=0; off<total; off+=2048) {
        word block=map[off/LEB];
        if (!block || page(block*64+2+(off%LEB)/2048,buf)) return 0;
        if (!off) {
            total=length(buf,INSTALLED);
#ifdef PINNED_ANDROID
            if (!total) total=android_length(buf);
#endif
            if (!total || total>CAPACITY) return 0;
        }
        copy_image(dest+off,buf,2048);
    }
    return total;
}
