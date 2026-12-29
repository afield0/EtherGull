// SPDX-License-Identifier: GPL-2.0-only
// FEL only. Keep the same code resident for every clock and width.
#include "selection.h"
#include "uart.h"
volatile word stage_status;

void stage1(void)
{
    if (*(volatile word *)0x44000bfc!=0x45470500) return;
    stage_status=0x45470cff;
    byte *scratch=(byte *)0x41000000;
    uart_puts("NAND start\r\n");
    int n=nand_bundle(scratch);
    uart_puts("NAND read\r\n");
    if (n>0 && android_unpack(scratch,n,(byte *)0x43000000,(byte *)0x43100000)) {
        stage_status=0x45470c00;
        uart_puts("NAND verified\r\n");
    } else {
        uart_puts("NAND failed\r\n");
    }
}
