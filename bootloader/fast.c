// SPDX-License-Identifier: GPL-2.0-only
// Shared between the SRAM boot path and a returning FEL rehearsal.
#include "selection.h"
#define REG(a) (*(volatile word *)(a))
#define SOURCE REG(0x440b4004)
extern void cache_run(void);

static word control(void)
{
    word c;
    __asm__ volatile("mrc p15,0,%0,c1,c0,0":"=r"(c));
    return c;
}

static word ticks(void)
{
    word lo, hi;
    __asm__ volatile("dsb sy\n isb\n mrrc p15,0,%0,%1,c14":"=r"(lo),"=r"(hi)::"memory");
    return lo;
}

#ifdef FEL_REHEARSAL
// The host byte-compared the previous staging pass. Require the same route
// and payload checksums after the new media read, before exiting the cache.
int verify_reload(int route, const word *sizes, const byte *tree, const byte *kernel)
{
    if (route!=INSTALLED || sizes[0]<40 || sizes[0]>0x40000 ||
        sizes[2]<48 || sizes[2]>0xb00000) return 0;
    if (__builtin_bswap32(((const word *)tree)[1])!=sizes[0] ||
        ((const word *)kernel)[11]!=sizes[2]) return 0;
    return ~ubi_crc(tree,sizes[0])==sizes[1] && ~ubi_crc(kernel,sizes[2])==sizes[3];
}
#endif

void workload(void)
{
    if ((control()&5)==5)
        SOURCE=select_kernel((byte *)0x41000000,(byte *)0x43000000,(byte *)0x43100000);
#ifdef FEL_REHEARSAL
    if (!verify_reload(SOURCE,(const word *)0x440c4000,
                       (const byte *)0x43000000,(const byte *)0x43100000)) SOURCE=0;
#endif
}

int fast_select(void)
{
    word original=control();
#ifdef CPU_TRIAL_1200
    const word expected_pll=0xb8003200;
#else
    const word expected_pll=0xb8002a00;
#endif
    if ((original&0x30000005) || REG(0x02002340)!=expected_pll ||
        REG(0x08140018)!=0x03000000 || REG(0x08140020)!=13 ||
        REG(0x02002f04) || REG(0x02002f00)) return 0;
    word start=ticks();
    SOURCE=0;
    volatile word *table=(volatile word *)0x44100000;
    for (word i=0;i<4096;i++) {
        word attr=0;
        if (i==0) attr=0x1402; // executable SRAM, normal non-cacheable
        if (i==0x20 || i==0x26 || i==0x36 || i==0x40) attr=0x10416;
        if (i>=0x400 && i<0x480)
            attr=i==0x441 ? 0x1412 : 0x1140e;
        table[i]=attr ? (i<<20)|attr : 0;
    }
    cache_run();
    REG(0x440b4000)=ticks()-start;
    if (control()!=original || REG(0x02002f04) || REG(0x02002f00)) return 0;
    return SOURCE;
}
