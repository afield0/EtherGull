// SPDX-License-Identifier: GPL-2.0-only
// Destructive test of freshly initialized Lume DDR3. Execute from SRAM only.
#include "uart.h"

typedef unsigned int u32;
#define REG(a) (*(volatile u32 *)(a))
#define FIRST 0x40000000u
#define LIMIT 0x48000000u
#define BLOCK 0x400000u

volatile u32 stage_status;

static u32 pattern(u32 address, u32 salt)
{
    return ((address >> 2) * 0x9e3779b1u) ^ salt;
}

void stage1(void)
{
    stage_status = 0x45470410;
    if (REG(0x02002c0c) != 0x10001 || (REG(0x03120004) & 7) != 1 ||
        (REG(0x03131040) & 3))
        return;
    // The host selects one of 32 blocks in the SRAM mailbox.
    u32 index = REG(0x48bf8);
    if (index >= (LIMIT-FIRST)/BLOCK)
        return;
    u32 start = FIRST + index * BLOCK;
    u32 end = start + BLOCK;
    // Verify continuity with the preceding block or original sparse test.
    if ((index ? REG(start-4) != pattern(start-4, 0x55aa55aa) :
                 REG(FIRST) != (FIRST ^ 0x55aa55aau)) ||
        REG(LIMIT-4) != ((LIMIT-4) ^ 0x55aa55aau))
        return;

    for (u32 pass = 0; pass < 2; ++pass) {
        u32 salt = pass ? 0x55aa55aa : 0xaa55aa55;
        uart_puts("fill\r\n");
        for (u32 a = start; a < end; a += 4)
            REG(a) = pattern(a, salt);
        __asm__ volatile("dsb sy" ::: "memory");
        uart_puts("check\r\n");
        for (u32 a = start; a < end; a += 4) {
            if (REG(a) != pattern(a, salt)) {
                stage_status = a;
                uart_puts("DDR3 mismatch\r\n");
                return;
            }
        }
    }
    stage_status = 0x45470411;
    uart_puts("DDR3 block OK\r\n");
}
