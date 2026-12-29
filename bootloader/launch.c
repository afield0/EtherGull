// SPDX-License-Identifier: GPL-2.0-only
// Single-core handoff from a Phase 6 FEL session. No storage access.
#include "uart.h"

typedef unsigned int u32;
#define REG(addr) (*(volatile u32 *)(addr))
#define KERNEL 0x43100000u
#define DTB 0x43000000u
#define USB0_GATE 0x02003304u

volatile u32 stage_status;
extern void linux_entry(u32 kernel, u32 tree);

void stage1(void)
{
    u32 control;
    stage_status = 0x45470701;
    __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(control));
    if (control & 5 || REG(0x44000bfc) != 0x45470500 ||
        REG(KERNEL+36) != 0x016f2818 || REG(DTB) != 0xedfe0dd0 ||
        REG(KERNEL+40) != 0 || REG(KERNEL+44) > 0xb00000 ||
        REG(KERNEL+44) < 48)
        return;

    stage_status = 0x45470702;
    if (uart_puts("EtherGull Linux entry=43100000 dtb=43000000\r\n"))
        return;

    // No further FEL transfers. Quiesce the ROM USB device before branching.
    __asm__ volatile("cpsid if" ::: "memory");
    REG(USB0_GATE) &= ~(1u << 24);
    __asm__ volatile("dsb sy" ::: "memory");
    stage_status = 0x45470700;
    linux_entry(KERNEL, DTB);
    for (;;)
        __asm__ volatile("wfi");
}
