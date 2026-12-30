// SPDX-License-Identifier: GPL-2.0-only
// T153 SPI0 RX -> fixed, non-cacheable DDR. No DMA into cached data or code.
#include "selection.h"
#include "spi_trial.h"
#define REG(a) (*(volatile word *)(a))
#define SPI(x) REG(0x04025000+(x))
#define DMA(x) REG(0x03001000+(x))
#define BUS REG(0x02002704)
#define MBUS REG(0x020025e0)
#define ACCESS REG(0x020025e4)
#define DESC 0x44110000u
#define PAGE 0x44111000u
#define BARRIER() __asm__ volatile("dsb sy" ::: "memory")

word trial_clock(void)
{
    if (TRIAL_CFG & ~0x3ffu || REG(0x020020a0)!=0xb8216310) return 0;
    if (TRIAL_TUNED && TRIAL_MHZ!=100) return 0;
    switch (TRIAL_MHZ) {
    case 24: return 0x80000000; // oscillator
    case 48: return 0x81000009; // PERI0 480 MHz / 10
    case 60: return 0x81000007;
    case 80: return 0x81000005;
    case 96: return 0x81000004;
    case 100: return 0x82000002; // PERI0 300 MHz / 3
    default: return 0;
    }
}

word trial_control(void)
{
    if (TRIAL_TUNED) return 0x904; // one cycle, with Lume's delay tap
    return TRIAL_MHZ==24 ? 0x2104 : 0x104;
}

void trial_stop(void)
{
    if (!TRIAL_DMA) return;
    SPI(0x18)=0;
    DMA(0x100)=0;
    BARRIER();
    BUS=1;
    BUS=TRACE[1];
    ACCESS=TRACE[3];
    MBUS=TRACE[2];
    BARRIER();
}

int trial_start(void)
{
#ifndef FAST_BOOT
    TRACE[0]=REG(0x02002f00);
    TRACE[1]=BUS;
    TRACE[2]=MBUS;
    TRACE[3]=ACCESS;
    TRACE[4]=0;
#endif
    if (TRIAL_MHZ>=60) SPI(4)|=4;
    if (TRIAL_TUNED) SPI(0x28)=0x80|0x2b;
    if (!TRIAL_DMA) return 1;
    if (BUS!=0) return 0;
    MBUS=TRACE[2]|1;
    ACCESS=TRACE[3]|(1u<<28);
    BUS=1;
    BARRIER();
    BUS=0x10001;
    BARRIER();
    if (BUS!=0x10001 || DMA(0x30) || DMA(0x100)) {
        trial_stop();
        return 0;
    }
    // DMA0 channel 0, SPI0 request 22, fixed source and incrementing
    // destination, 32-bit words in 16-beat bursts. No interrupt handler.
    volatile word *d=(volatile word *)DESC;
    d[0]=(0x4c0u<<16) | 0x5c0 | 22;
    d[1]=0x04025300;
    d[2]=PAGE;
    d[3]=2048;
    d[4]=0x108;
    d[5]=0xfffff800;
    DMA(0x134)=0;
    DMA(0x104)=0;
    BARRIER();
    return 1;
}

int trial_page(byte *dst)
{
    // One 1-1-4 cache read of a complete page after ECC checks.
    DMA(0x138)=15;
    DMA(0x108)=DESC;
    SPI(0x14)=~0u;
    SPI(0x18)=0x140;
    SPI(0x30)=2052;
    SPI(0x34)=4;
    SPI(0x38)=(1u<<29)|4;
    SPI(0x200)=0x6b;
    BARRIER();
    DMA(0x100)=1;
    BARRIER();
    SPI(8)=(1u<<31)|trial_control();
    int ok=0;
    for (word i=0;i<100000;i++) {
        word flags=SPI(0x14), irq=DMA(0x138);
        if ((flags&0x700) || (irq&8)) break;
        if ((flags&0x1000) && (irq&4) && !(DMA(0x100)&1) &&
            !DMA(0x118) && !(SPI(0x1c)&255) && !(SPI(8)>>31)) {
            ok=1;
            break;
        }
    }
    if (!ok) {
        TRACE[5]=SPI(0x14);
        TRACE[6]=SPI(0x1c);
        TRACE[7]=DMA(0x138);
        TRACE[8]=DMA(0x118);
        TRACE[9]=DMA(0x100);
    }
    SPI(0x18)=0;
    DMA(0x100)=0;
    BARRIER();
    if (!ok) return 7;
    copy_image(dst,(const byte *)PAGE,2048);
    TRACE[4]++;
    return 0;
}
