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
#ifdef FAST_BOOT
    extern int fast_select(void);
#ifdef FEL_REHEARSAL
    if (uart_puts("FEL fast selection\r\n")) return;
#else
    extern int cpu_fast(void);
    if (!cpu_fast()) {
        uart_puts("CPU clock preflight failed\r\n");
        return;
    }
#ifndef SD_ONLY
    // The ROM may have left SPI0 clocked after loading this image. Only the
    // NAND reset path owns this controller. Never disturb an active transfer.
    volatile u32 *gate=(volatile u32 *)0x02002f04;
    volatile u32 *clock=(volatile u32 *)0x02002f00;
    if (*gate==0x10001 && (*clock & (1u<<31))) {
        if (*(volatile u32 *)0x04025008 & (1u<<31)) {
            uart_puts("SPI0 still active\r\n");
            return;
        }
        *gate=1;
        *gate=0;
    }
    if (!*gate) *clock=0;
    __asm__ volatile("dsb sy" ::: "memory");
#endif
#endif
#ifdef E907_SPLASH
    extern int splash_start(void);
    extern void splash_stop(int selected);
    uart_puts("E907 preflight\r\n");
    int active=splash_start();
#endif
    int source=fast_select();
#ifdef E907_SPLASH
#ifdef SD_ONLY
#ifdef LAB_CARD
    // A fast SD read can beat the 2 MHz splash. Bound the extra wait
    // with the 24 MHz physical timer and keep reset ownership on ARM.
    if (active && source==SD_DEV) {
        u32 start, now, hi;
        __asm__ volatile("mrrc p15,0,%0,%1,c14":"=r"(start),"=r"(hi));
        do {
            if (*(volatile u32 *)0x42008000==0x45474f4b) break;
            __asm__ volatile("mrrc p15,0,%0,%1,c14":"=r"(now),"=r"(hi));
        } while (now-start<12000000);
    }
#endif
    if (active) splash_stop(source==SD_DEV);
#else
    if (active) splash_stop(source==INSTALLED);
#endif
#endif
#else
    int source=select_kernel((byte *)0x41000000,(byte *)0x43000000,(byte *)0x43100000);
#endif
    if (!source) {
        uart_puts("No valid development or installed image\r\n");
        return;
    }
#ifdef FEL_REHEARSAL
    if (source!=INSTALLED || uart_puts("FEL / NAND verified\r\n")) return;
#elif defined(SD_ONLY)
    uart_puts("Fast SD / SD\r\n");
#else
    uart_puts(source==SD_DEV ? "NAND / SD\r\n" : "NAND / NAND\r\n");
#endif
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
