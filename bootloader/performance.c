// SPDX-License-Identifier: GPL-2.0-only
// Isolated FEL experiments. Only the SPI trial uses DMA, into uncached RAM.
#include "selection.h"
#include "uart.h"
#define REG(a) (*(volatile word *)(a))
#ifdef SPI_TRIAL
#include "spi_trial.h"
#define ARG REG(TRIAL_BASE+0x2ff8)
#else
#define ARG REG(0x44082ff8)
#endif
#define OUT ((volatile word *)0x44084000)
#define COUNT (2u*1024*1024)
#define OK 0x45470e00
volatile word stage_status;
extern void cache_run(void);

static word ticks(void)
{
    word lo,hi;
    __asm__ volatile("dsb sy\n isb\n mrrc p15,0,%0,%1,c14":"=r"(lo),"=r"(hi)::"memory");
    return lo;
}

static word control(void)
{
    word c;
    __asm__ volatile("mrc p15,0,%0,c1,c0,0":"=r"(c)::"memory");
    return c;
}

static int bandwidth(void)
{
    volatile word *a=(volatile word *)0x45000000, *b=(volatile word *)0x46000000;
    word start=ticks();
    for (word i=0;i<COUNT;i++) a[i]=i^0x555aaaa5;
    word written=ticks(), sum=0;
    for (word i=0;i<COUNT;i+=4) sum+=a[i]+a[i+1]+a[i+2]+a[i+3];
    word read=ticks();
    copy_image((byte *)b,(byte *)a,4*COUNT);
    word copied=ticks();
    OUT[2]=written-start;
    OUT[3]=read-written;
    OUT[4]=copied-read;
    OUT[5]=sum;
    for (word i=0;i<COUNT;i++)
        if (b[i]!=(i^0x555aaaa5)) return 0;
    return 1;
}

void workload(void)
{
    word arg=ARG;
    OUT[1]=control();
    if ((OUT[1]&5)!=((arg&1)?5:0)) return;
    word start=ticks();
    if (arg<2) {
        if (!bandwidth()) return;
    } else {
        byte *scratch=(byte *)0x41000000, *tree=(byte *)0x43000000, *z=(byte *)0x43100000;
        if (arg<4) {
            int n=nand_bundle(scratch);
            OUT[2]=ticks()-start;
            if (n<=0 || !android_unpack(scratch,n,tree,z)) return;
        } else if (select_kernel(scratch,tree,z)!=SD_DEV) return;
    }
    OUT[6]=ticks()-start;
    stage_status=OK;
}

void stage1(void)
{
    stage_status=OK+1;
    word s=control(), arg=ARG;
    if (REG(0x44000bfc)!=0x45470500 || (s&0x30000005) || arg>5) return;
#ifdef SPI_TRIAL
    if (arg!=3) return;
#endif
    OUT[0]=s;
    OUT[7]=REG(0x03130004);
    OUT[8]=REG(0x0313001c);
    OUT[9]=REG(0x02002340);
    word start=ticks();
    if (arg&1) {
        volatile word *table=(volatile word *)0x44100000;
        // ARM short descriptors, domain 0, privileged RW, identity mapped.
        // Only the four peripheral sections and 128 MiB RAM are valid.
        for (word i=0;i<4096;i++) {
            word attr=0;
            if (i==0x20 || i==0x26 || i==0x36 || i==0x40)
                attr=0x10416; // shared Device, XN
#ifdef SPI_TRIAL
            if (i==0x30) attr=0x10416; // DMA0
#endif
            if (i>=0x400 && i<0x480)
                attr=i==0x441 ? 0x1412 : 0x1140e; // NC table, WBWA DDR
            table[i]=attr ? (i<<20)|attr : 0;
        }
        cache_run();
    } else workload();
    OUT[10]=ticks()-start;
    if (control()!=s) stage_status=OK+2;
    uart_puts(stage_status==OK ? "Perf OK\r\n" : "Perf failed\r\n");
}
