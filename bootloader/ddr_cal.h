// SPDX-License-Identifier: GPL-2.0-only
// T153 x16. All scratch, code and stack remain in SRAM until acceptance.
#include "ddr_types.h"
static void apply_cal(void)
{
    update(P(0x3064), 0x7ff, (ca_delay<<4)|3);
    for (u32 i=0; i<2; ++i) {
        struct lane *l=&cal[i];
        u32 b=P(0x4000+i*0x1000);
        update(P(0x2010+i*4),0x7f00000,l->ref<<20);
        update(b+0x44,0x1ff,l->phase);
        update(b+0x4c,63,l->strobe);
        update(b+0x50,63,l->strobe);
        for (u32 d=0; d<2; ++d)
            for (u32 j=0; j<2; ++j)
                REG(b+0x60+16*d+4*j)=l->bits[d][j];
        update(b+0x68,63,l->bits[0][0]&63);
    }
}

static u32 probe(u32 n)
{
    volatile u32 *ram=(volatile u32 *)0x42000000;
    u32 bad=0;
    for (u32 pass=0; pass<2; ++pass) {
        u32 seed=pass ? 0x7153ab91 : 0xabc12e7b;
        for (u32 i=0; i<n; ++i) {
            seed=seed*1664525+1013904223;
            ram[i]=seed^(i&1 ? ~0u : 0);
        }
        __asm__ volatile("dsb sy" ::: "memory");
        seed=pass ? 0x7153ab91 : 0xabc12e7b;
        for (u32 i=0; i<n; ++i) {
            seed=seed*1664525+1013904223;
            bad|=ram[i]^(seed^(i&1 ? ~0u : 0));
        }
    }
    return (bad|(bad>>16))&65535;
}

#include "ddr_record.h"
extern int nand_params(unsigned char *dest);
static int saved_profile(void)
{
#ifdef DDR_FORCE_MEASURE
    (void)decode_record;
    return 0;
#else
    static u32 page[513]; // includes the spare area marker byte
    return nand_params((unsigned char *)page)==1 &&
           decode_record(page,(const volatile u32 *)0x03006200);
#endif
}

static void commit_taps(void)
{
    apply_cal();
    update(P(0x2000),0,4);
    update(P(0x2000),4,0);
    update(P(0xc4),0x80,0);
    update(P(0xc4),0,0x80);
    __asm__ volatile("dsb sy" ::: "memory");
    for (volatile u32 i=0;i<256;i++) {}
}

#include "ddr_scan.h"

static void report_cal(void)
{
    for (u32 i=0;i<2;i++) {
        struct lane *l=&cal[i];
        uart_puts("DDR lane");
        trace_word(i);
        trace_word(l->ref);
        trace_word(l->phase);
        trace_word(l->strobe);
        for (u32 d=0;d<2;d++)
            for (u32 j=0;j<2;j++) trace_word(l->bits[d][j]);
        uart_puts("\r\n");
    }
}
