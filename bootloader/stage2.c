// SPDX-License-Identifier: GPL-2.0-only
// Returning DRAM execution probe. Inherit UART0 and preserve the ROM's mode.
#include "uart.h"

volatile unsigned int stage_status;

static int hex32(unsigned int word)
{
    char digits[9];
    for (unsigned int i = 0; i < 8; ++i) {
        digits[7-i] = "0123456789abcdef"[word & 15];
        word >>= 4;
    }
    digits[8] = 0;
    return uart_puts(digits);
}

void stage2(unsigned int entry, unsigned int stack)
{
    if (stage_status || entry != 0x44000000 || stack != 0x44000ff8) {
        stage_status = 0x45470501;
        return;
    }
    // The host places a new value immediately below the result on every run.
    unsigned int nonce = *(volatile const unsigned int *)0x44000bf8;
    stage_status = 0x45470502;
    if (uart_puts("EtherGull stage2 DRAM entry=") || hex32(entry) ||
        uart_puts(" sp=") || hex32(stack) || uart_puts(" nonce=") ||
        hex32(nonce) || uart_puts("\r\n"))
        return;
    stage_status = 0x45470500;
}
