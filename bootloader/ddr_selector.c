// SPDX-License-Identifier: GPL-2.0-only
// Only called from the SRAM reset path after both DDR tests and CPU setup.
// Use the returning selector's DDR layout without impersonating a FEL session.
#include "selection.h"
#include "uart.h"

#define ENTRY 0x440b0000u
#define STATUS (*(volatile word *)(ENTRY + 0x2ffc))
extern const byte selector_start[], selector_end[];

int fast_select(void)
{
    word n=(word)selector_end-(word)selector_start;
    if (!n || n>0x2ff8 || (n&3)) return 0;
    volatile byte *dst=(volatile byte *)ENTRY;
    for (word i=0; i<n; ++i) dst[i]=selector_start[i];
    STATUS=0;
    __asm__ volatile("dsb sy" ::: "memory");
    for (word i=0; i<n; ++i)
        if (dst[i]!=selector_start[i]) return 0;
    if (uart_puts("DDR selector ready\r\n")) return 0;
    __asm__ volatile("mcr p15,0,%0,c7,c5,0\n dsb sy\n isb" :: "r"(0) : "memory");
    ((void (*)(void))ENTRY)();
    word result=STATUS;
#ifndef SD_ONLY
    if (result==0x45470b00+INSTALLED) return INSTALLED;
#endif
    if (result==0x45470b00+SD_DEV) return SD_DEV;
    return 0;
}
