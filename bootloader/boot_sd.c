// SPDX-License-Identifier: GPL-2.0-only
// Shared final boot path for eGON reset and the USB rehearsal.
#include "uart.h"
#include "selection.h"
typedef unsigned int u32;
extern int sd_main(void);
extern void linux_entry(u32 kernel, u32 tree);
#ifdef FEL_REHEARSAL
volatile u32 stage_status;
void stage1(void)
{
    if (*(volatile u32 *)0x44000bfc != 0x45470500) return;
#else
extern volatile u32 stage_status;
void boot_sd(void)
{
    if (stage_status != 0x45470400) return;
#endif
    u32 control;
    __asm__ volatile("mrc p15,0,%0,c1,c0,0" : "=r"(control));
    if (control & 5) return;
    stage_status=0x454709ff;
#ifdef NAND_BOOT
    int source=select_kernel((byte *)0x41000000,(byte *)0x43000000,(byte *)0x43100000);
    if (!source) {
        uart_puts("No valid development or installed image\r\n");
        return;
    }
    uart_puts(source==SD_DEV ? "NAND / SD\r\n" : "NAND / NAND\r\n");
    stage_status=0x45470900;
#else
    uart_puts("EtherGull direct microSD\r\n");
    int error=sd_main();
    stage_status=0x45470900+error;
    if (error) {
        uart_puts("microSD read failed\r\n");
        return;
    }
#endif
    uart_puts("EtherGull Linux entry=43100000 dtb=43000000\r\n");
    __asm__ volatile("cpsid if" ::: "memory");
#ifdef FEL_REHEARSAL
    *(volatile u32 *)0x02003304 &= ~(1u<<24);
#endif
    linux_entry(0x43100000,0x43000000);
}
