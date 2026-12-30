// SPDX-License-Identifier: GPL-2.0-only
// Single-use RV32 firmware. ARM resets this core before entering Linux.
typedef unsigned int u32;
typedef unsigned char u8;
#define REG(a) (*(volatile u32 *)(a))
#define SPI(x) REG(0x04026000+(x))
#define PD(x) REG(0x03604200+(x))
#define PG(x) REG(0x03604380+(x))
#define STATUS REG(0x42008000)
#define START (1u<<31)
extern const u8 art[], art_end[];

static u32 cycles(void)
{
    u32 c;
    __asm__ volatile("csrr %0,mcycle":"=r"(c));
    return c;
}

static void delay(u32 ms)
{
    u32 start=cycles();
    while (cycles()-start < ms*600000) {}
}

static int send(const u8 *data,u32 n)
{
    SPI(0x14)=~0u;
    SPI(0x30)=n;
    SPI(0x34)=n;
    SPI(0x38)=n;
    volatile u8 *fifo=(volatile u8 *)0x04026200;
    if (n==64) {
        /* Keep byte-wide writes and reduce branches on the DDR-backed core. */
        for (u32 i=0;i<n;i+=4) {
            *fifo=data[i]; *fifo=data[i+1]; *fifo=data[i+2]; *fifo=data[i+3];
        }
    } else {
        for (u32 i=0;i<n;i++) *fifo=data[i];
    }
    SPI(8)=START|0x2104;
    u32 start=cycles();
    while (SPI(8)&START)
        if (cycles()-start>1200000) return 0;
    return (SPI(0x14)&(1<<12))!=0;
}

static int cmd(u8 op,const u8 *data,u32 n)
{
    PG(0x18)=1<<14;
    if (!send(&op,1)) return 0;
    PG(0x14)=1<<14;
    return !n || send(data,n);
}

void draw(void)
{
    STATUS=1;
    u32 start=cycles();
    PD(0x18)=1<<16;
    PD(8)=(PD(8)&~15u)|1;
    PG(0x14)=1<<14;
    PG(0x18)=1<<15;
    PG(4)=(PG(4)&0x00ffffff)|0x11000000;
    delay(20);
    PG(0x14)=1<<15;
    delay(150);
    STATUS=2;
    if (!cmd(0x11,0,0)) return;
    delay(120);
    STATUS=3;
    if (!cmd(0x36,(u8[]){0x70},1) || !cmd(0x3a,(u8[]){0x55},1) ||
        !cmd(0x21,0,0) || !cmd(0x13,0,0) ||
        !cmd(0x2a,(u8[]){0,0,1,63},4) || !cmd(0x2b,(u8[]){0,0,0,239},4) ||
        !cmd(0x2c,0,0)) return;
    STATUS=4;
    const unsigned short colors[]={0x0863,0xefbf,0x47d6,0x455f};
    unsigned short buf[32];
    u32 bytes=0;
    for (const u8 *p=art;p<art_end;p++) {
        u32 c=colors[*p>>6];
        unsigned short pixel=(c>>8)|(c<<8);
        u32 n=(*p&63)+1;
#ifdef COMPACT
        if (n==64) {
            if (++p==art_end || !*p) return;
            n=64 * *p;
        }
#endif
        for (;n;n--) {
            buf[(bytes>>1)&31]=pixel;
            bytes+=2;
            if (!(bytes&63) && !send((const u8 *)buf,64)) return;
        }
    }
    if (bytes!=153600 || !cmd(0x29,0,0)) return;
    delay(20);
    PD(0x14)=1<<16;
    REG(0x42008004)=cycles()-start;
    __asm__ volatile("fence iorw,iorw" ::: "memory");
    STATUS=0x45474f4b;
}
