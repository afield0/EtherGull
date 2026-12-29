// SPDX-License-Identifier: GPL-2.0-only
#include "uart.h"

volatile unsigned int stage_status;

void stage1(void)
{
    if (stage_status) {
        stage_status = 0x4547ffffu;
        return;
    }
    stage_status = 0x45470101u;
    int error = uart_init();
    if (!error)
        error = uart_banner();
    stage_status = 0x45470200u | (unsigned int)error;
}
