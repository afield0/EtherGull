// SPDX-License-Identifier: GPL-2.0-only
// Read-only peripheral snapshot from the FEL boot CPU. Read MMIO as aligned
// words because some registers do not support the ROM's byte-wise accesses.
typedef unsigned int word;
volatile word stage_status;
#define READ(a) (*(volatile const word *)(a))

void stage1(void)
{
    volatile word *out=(volatile word *)0x4bb80;
    word mpidr;
    __asm__ volatile("mrc p15,0,%0,c0,c0,5":"=r"(mpidr));
    if (mpidr & 0xffffff) return;
    out[0]=mpidr;
    for (word i=0; i<4; ++i) {
        out[1+i]=READ(0x07050070+i*4);
        out[5+i]=READ(0x09010060+i*4);
    }
    out[9]=READ(0x090100c8);
    out[10]=READ(0x090100f8);
    out[11]=READ(0x090100fc);
    stage_status=0x45471000;
}
