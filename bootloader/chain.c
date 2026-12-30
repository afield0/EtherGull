// SPDX-License-Identifier: GPL-2.0-only
// One cold FEL invocation. The ROM supplied only the SRAM image.
#include "uart.h"

typedef unsigned int u32;
extern volatile u32 stage_status;
extern const unsigned char payload_start[], payload_end[];

#define ENTRY 0x44000000u
#define WORD(addr) (*(volatile u32 *)(addr))

void chain(void)
{
    if (stage_status != 0x45470400)
        return; // Keep DDR diagnostics intact.

#ifdef FAST_BOOT
    /* Read the full PLL fraction on ARM. The FEL byte reader exposes
     * only the low halfword at this PHY register. */
    if ((WORD(0x03130004)&0x7ffffff0)!=0x600004d0 || (WORD(0x0313001c)&0x307))
        return;
#endif
    stage_status = 0x45470601;
    u32 control;
    __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(control));
    // Only the physical, uncached data path used by the ROM is supported.
    if (control & 5)
        return;

    u32 size = (u32)payload_end - (u32)payload_start;
    if (!size || size > 0xbf8 || (size & 3))
        return;
    volatile unsigned char *dest = (volatile unsigned char *)ENTRY;
    stage_status = 0x45470602;
    for (u32 i = 0; i < size; ++i)
        dest[i] = payload_start[i];
    WORD(ENTRY + 0xbf8) = WORD(0x49bf8);
    WORD(ENTRY + 0xbfc) = 0xa5a5a5a5;
    __asm__ volatile("dsb sy" ::: "memory");
    for (u32 i = 0; i < size; ++i)
        if (dest[i] != payload_start[i])
            return;

    // Make freshly written instructions visible before switching stacks.
    stage_status = 0x45470603;
    uart_puts("SRAM calling DRAM\r\n");
    __asm__ volatile("mcr p15, 0, %0, c7, c5, 0\n"
                     "dsb sy\n"
                     "isb" :: "r"(0) : "memory");
    ((void (*)(void))ENTRY)();
    if (WORD(ENTRY + 0xbfc) != 0x45470500)
        return;
    stage_status = 0x45470600;
    uart_puts("DRAM returned to SRAM\r\n");
}
