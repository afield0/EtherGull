// SPDX-License-Identifier: GPL-2.0-only
#include "uart.h"

#define REG(addr) (*(volatile unsigned int *)(addr))
#define PB_CFG1 REG(0x03604104)
#define PB_PULL0 REG(0x03604130)
#define UART_CLK REG(0x02002538)
#define UART_GATE REG(0x02002e00)
#define THR_DLL REG(0x02600000)
#define IER_DLH REG(0x02600004)
#define LCR REG(0x0260000c)
#define LSR REG(0x02600014)

int uart_init(void)
{
    // Select the undivided 24 MHz oscillator before releasing UART0.
    UART_CLK &= ~0x0700001fu;
    UART_GATE |= 1u;
    UART_GATE |= 1u << 16;
    PB_PULL0 = (PB_PULL0 & ~(15u << 18)) | (5u << 18);
    PB_CFG1 = (PB_CFG1 & ~0xff0u) | 0x220u; // PB9 TX, PB10 RX

    LCR = 3;
    IER_DLH = 0;
    LCR = 0x83;
    if (LCR != 0x83) {
        LCR = 3;
        return 1;
    }
    THR_DLL = 13; // 24 MHz / (16 * 13) = 115385 baud
    IER_DLH = 0;
    LCR = 3;
    return 0;
}

static int ready(unsigned int mask)
{
    for (unsigned int n = 100000; n; --n)
        if (LSR & mask)
            return 1;
    return 0;
}

int uart_puts(const char *p)
{
    // The returning probe inherits the console. Never write the divisor
    // through the shared TX register if DLAB is still set.
    if (LCR != 3)
        return 1;
    for (; *p; ++p) {
        if (!ready(1u << 5))
            return 2;
        THR_DLL = *p;
    }
    return ready(1u << 6) ? 0 : 3;
}

int uart_banner(void)
{
    return uart_puts("EtherGull stage1 UART0 OK\r\n");
}
