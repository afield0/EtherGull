// SPDX-License-Identifier: GPL-2.0-only
// Run the exact media selection logic and return to FEL without entering Linux.
#include "selection.h"
#include "uart.h"
volatile word stage_status;
void stage1(void)
{
    if (*(volatile word *)0x44000bfc!=0x45470500) return;
    stage_status=0x45470bff;
    uart_puts("Checking SD then NAND\r\n");
    int source=select_kernel((byte *)0x41000000,(byte *)0x43000000,(byte *)0x43100000);
    stage_status=0x45470b00+source;
    uart_puts(source==SD_DEV ? "Selected SD\r\n" :
              source==INSTALLED ? "Selected NAND\r\n" : "No image\r\n");
}
