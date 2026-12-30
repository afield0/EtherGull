// SPDX-License-Identifier: GPL-2.0-only
// Lume SD lab only. ARM owns reset and the deadline, never waits on RV.
#include "uart.h"
typedef unsigned int u32;
#define REG(a) (*(volatile u32 *)(a))
#define CFG REG(0x02002b9c)
#define CLOCK REG(0x02002b80)
#define TS REG(0x02002b88)
#define RESET REG(0x02002b94)
#define BUS REG(0x02002f0c)
#define SCLK REG(0x02002f08)
#define STATUS REG(0x42008000)
#define SYNC() __asm__ volatile("dsb sy" ::: "memory")
extern const u32 rv_start[],rv_end[];

int splash_start(void)
{
    if (RESET || CFG || CLOCK || TS || BUS || SCLK) return 0;
    volatile u32 *dst=(volatile u32 *)0x42000000;
    u32 count=((u32)rv_end-(u32)rv_start)/4;
    if (!count || count>8192) return 0;
    for (u32 i=0;i<count;i++) dst[i]=rv_start[i];
    STATUS=0;
    SYNC();
    for (u32 i=0;i<count;i++) if (dst[i]!=rv_start[i]) return 0;

    REG(0x03604230)=(REG(0x03604230)&~(3u<<20))|(1u<<20);
    REG(0x03604204)=(REG(0x03604204)&~0xfff00u)|0x44400;
    BUS=1;
#ifdef SD_ONLY
    SCLK=0x8000000b; // 24 MHz / 12
#else
    SCLK=0x80000003; // 24 MHz / 4
#endif
    BUS=0x10001;
    REG(0x04026004)=0x83;
    REG(0x04026008)=0x2104;
    CFG=0x10001;
    SYNC();
    REG(0x01a00204)=0x42000000;
    CLOCK=0x83000000; // PERI0 600 MHz
    TS=0x80000000;
    SYNC();
    RESET=0x20000;
    SYNC();
#ifndef SPLASH_TEST_STALL
    RESET=0x30000;
#endif
    SYNC();
    uart_puts("E907 started\r\n");
    return 1;
}

static void hex(u32 x)
{
    char buf[11];
    buf[8]=13; buf[9]=10; buf[10]=0;
    for (int i=7;i>=0;i--,x>>=4) buf[i]="0123456789abcdef"[x&15];
    uart_puts(buf);
}

// Set only the opt-in byte in a verified lab tree, without changing FDT sizes.
static int publish(unsigned char *tree)
{
#ifdef SD_ONLY
    static const char token[]=" ethergull_splash=0 loglevel=4 ethergull_source=sd";
#else
    static const char token[]=" ethergull_splash=0 ethergull_source=nand";
#endif
    u32 size=__builtin_bswap32(((u32 *)tree)[1]);
    if (size>0x40000) return 0;
    for (u32 i=40;i+sizeof(token)<=size;i++) {
        u32 j=0;
        while (j<sizeof(token) && tree[i+j]==token[j]) j++;
        if (j==sizeof(token)) {
            tree[i+sizeof(" ethergull_splash=")-1]='1';
            return 1;
        }
    }
    return 0;
}

void splash_stop(int selected)
{
    RESET=0x20000;
    SYNC();
    RESET=0;
    SYNC();
    if (RESET) {
        uart_puts("E907 reset failed\r\n");
        for (;;) __asm__ volatile("wfi");
    }
    TS=0;
    CLOCK=0;
    CFG=0;
    BUS=1;
    BUS=0;
    SCLK=0;
    SYNC();
    if (selected && STATUS==0x45474f4b && (REG(0x03604210)&(1<<16)) &&
        publish((unsigned char *)0x43000000)) {
        uart_puts("E907 frame cycles ");
        hex(REG(0x42008004));
    } else {
        REG(0x03604218)=1<<16;
        uart_puts("E907 fallback ");
        hex(STATUS);
    }
}
