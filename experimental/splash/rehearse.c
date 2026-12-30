// SPDX-License-Identifier: GPL-2.0-only
// RAM-only test after init-fast and verified uploads. Approximate NAND deadline.
#include "uart.h"
typedef unsigned int u32;
extern int splash_start(void);
extern void splash_stop(int);
extern void linux_entry(u32,u32);
volatile u32 stage_status;

static u32 ticks(void)
{
    u32 lo,hi;
    __asm__ volatile("isb; mrrc p15,0,%0,%1,c14":"=r"(lo),"=r"(hi));
    return lo;
}

void stage1(void)
{
    if (*(volatile u32 *)0x44000bfc!=0x45470500 ||
        *(volatile u32 *)0x02002340!=0xb8002a00 ||
        *(volatile u32 *)0x43100024!=0x016f2818 ||
        *(volatile u32 *)0x43000000!=0xedfe0dd0) return;
    if (!splash_start()) return;
    u32 start=ticks();
    while (ticks()-start<900*24000) {}
    splash_stop(1);
    uart_puts("EtherGull Linux entry=43100000 dtb=43000000\r\n");
    *(volatile u32 *)0x02003304 &= ~(1u<<24);
    linux_entry(0x43100000,0x43000000);
}
