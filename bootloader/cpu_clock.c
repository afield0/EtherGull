// SPDX-License-Identifier: GPL-2.0-only
// T153 FEL experiment. Keep the cluster on the oscillator while changing N.
typedef unsigned int u32;
#define REG(a) (*(volatile u32 *)(a))
#define PLL REG(0x02002340)
#define SOURCE REG(0x08140018)
#define DIV REG(0x08140020)
#define PLL_SOURCE (3u << 24)
#define UPDATE (1u << 26)
#define LOCK (1u << 28)
#define FACTOR (255u << 8)
#define READY 0xb8000000u
#define STATUS 0x45470d00u
#ifdef FAST_BOOT
static volatile u32 stage_status;
#else
volatile u32 stage_status;
#endif

static int select_source(u32 source)
{
    SOURCE=source;
    __asm__ volatile("dsb sy\n isb" ::: "memory");
    return SOURCE==source;
}

static int set_factor(u32 target)
{
    PLL=target & ~LOCK;
    PLL=(target & ~LOCK) | UPDATE;
    __asm__ volatile("dsb sy" ::: "memory");
    for (u32 i=0; i<20000; ++i) {
        if (PLL!=target) continue;
        // Allow lock to settle before reconnecting the cluster.
        for (u32 j=0; j<256; ++j)
            if (PLL!=target) return 0;
        return 1;
    }
    return 0;
}

static int valid(u32 n)
{
#if !defined(FAST_BOOT) || defined(CPU_TRIAL_1200)
    // This Lume's SID speed code 0x26 maps to vf0602. No PWM writes.
    if (n==50) return REG(0x03006220)>>16==0x26;
#endif
    return n==20 || n==30 || n==42;
}

static void configure(u32 mhz)
{
    stage_status=STATUS+1;
    u32 old=PLL, n=mhz/24;
#ifndef FAST_BOOT
    REG(0x44033bd0)=old;
    REG(0x44033bd4)=SOURCE;
    REG(0x44033bd8)=DIV;
    REG(0x44033bdc)=REG(0x03604104);
    REG(0x44033be0)=REG(0x03604130);
    REG(0x44033be4)=mhz;
    REG(0x44033be8)=REG(0x44000bfc);
    if (REG(0x44000bfc)!=0x45470500) return;
#endif
    // PB13 controls the CPU supply on Lume. Allow only high-impedance
    // GPIO input or disabled IO, with neither internal pull selected.
    u32 mode=(REG(0x03604104)>>20)&15;
    if (!valid(n) || n*24!=mhz ||
        (old & ~FACTOR)!=READY || !valid((old & FACTOR)>>8) ||
        SOURCE!=PLL_SOURCE || DIV!=0x0d ||
        (mode!=0 && mode!=15) || (REG(0x03604130)&(3u<<26))) return;
    u32 target=READY | (n<<8);
    if (old!=target) {
        stage_status=STATUS+2;
        if (!select_source(0)) return;
        if (!set_factor(target)) {
            stage_status=STATUS+3;
            if (set_factor(old) && select_source(PLL_SOURCE)) stage_status=STATUS+4;
            return;
        }
        stage_status=STATUS+5;
        if (!select_source(PLL_SOURCE)) return;
    }
    stage_status=STATUS;
}

#ifdef FAST_BOOT
int cpu_fast(void)
{
    if (PLL==0xb8001400) {
        configure(720);
        if (stage_status!=STATUS) return 0;
    }
    configure(1008);
#ifdef CPU_TRIAL_1200
    if (stage_status!=STATUS) return 0;
    configure(1200);
#endif
    return stage_status==STATUS;
}
#else
void stage1(void)
{
    configure(REG(0x44033bf8));
}
#endif
