// SPDX-License-Identifier: GPL-2.0-only
// Lume T153, single rank 128 MiB DDR3 x16. SRAM startup only, no live DRAM users.
#include "uart.h"

#ifdef DDR_CAL
// Keep the one-way FEL rehearsal within its 16 KiB SRAM window.
#pragma GCC target("thumb")
#endif
typedef unsigned int u32;
#define REG(a) (*(volatile u32 *)(a))
#define BUS 0x02002588
#define GATE 0x02002c0c
#define RTC_CFG 0x070901f4
#define COM 0x03110000
#define CTL 0x03120000
#define PHY 0x03130000
#define P(x) (PHY + (x))
#define C(x) (CTL + (x))
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))

volatile u32 stage_status;

static void update(u32 addr, u32 mask, u32 bits)
{
    REG(addr) = (REG(addr) & ~mask) | bits;
}

static void settle(void)
{
    __asm__ volatile("dsb sy" ::: "memory");
    for (volatile u32 i = 0; i < 30000; ++i) {}
}

static int wait_for(u32 addr, u32 mask, u32 value)
{
    for (u32 i = 0; i < 500000; ++i)
        if ((REG(addr) & mask) == value)
            return 1;
    return 0;
}

static void trace_word(u32 value)
{
    char text[10];
    text[0]=' ';
    text[9]=0;
    for (u32 i=8; i; --i, value>>=4)
        text[i]="0123456789abcdef"[value&15];
    uart_puts(text);
}

static int lock_ddr(void)
{
    // DDR0 supplies the memory clock. Leave outputs gated until lock.
    // Retry once with the previous simultaneous enable sequence.
    for (u32 attempt=0; attempt<2; ++attempt) {
        for (u32 i=0; i<=0x200; i+=0x200)
            update(P(i), 0xa8000000, 0);
        settle();
        for (u32 i=0; i<=0x200; i+=0x200)
            update(P(i), 0, attempt ? 0xa8000000 : 0x80000000);
        if (!attempt) {
            settle();
            for (u32 i=0; i<=0x200; i+=0x200)
                update(P(i), 0, 1u<<29);
        }
        if (wait_for(P(0), 1u<<28, 1u<<28)) {
            for (u32 i=0; i<=0x200; i+=0x200)
                update(P(i), 0, 1u<<27);
            settle();
            return 1;
        }
        uart_puts("DDR PLL timeout");
        trace_word(REG(P(0)));
        trace_word(REG(P(4)));
        trace_word(REG(P(0x200)));
        uart_puts("\r\n");
    }
    return 0;
}

static int clocks(int fast)
{
    if (!fast) {
        // Require the ROM's locked peripheral PLL and untouched DRAMC reset.
        if ((REG(GATE) & 0x10001) != 1 || (REG(0x020020a0) & 0x98000000) != 0x98000000)
            return 0;
        // The Lume factory MMIO trace writes these RTC fields before DDR.
        // Cold power-up cannot rely on settings surviving from an earlier boot.
        uart_puts("rtc before");
        trace_word(REG(RTC_CFG));
        update(RTC_CFG, 0xff1, 0xb0);
        settle();
        update(0x03000160, 2, 0); // external ZQ reference
        REG(0x03000188) = 0x19220000;
        update(0x07010254, 0, 1);
        settle();
        update(RTC_CFG, 0, 1u<<2);
        settle();
        uart_puts(" after");
        trace_word(REG(RTC_CFG));
        uart_puts("\r\nbus\r\n");
    } else if (REG(GATE)!=0x10001) return 0;
    update(BUS, 0x80000000, 0x08000000);
    update(BUS, 0x40000000, 0x08000000);
    update(GATE, 1, 0);
    if (fast) update(GATE, 1u<<16, 0);
    settle();
    update(BUS, 0x0700001f, 0x09000000); // PERI0 480 MHz
    update(GATE, 0, 0x10000);
    update(BUS, 0, 0x48000000);
    update(GATE, 0, 1);
    update(BUS, 0, 0x88000000);
    settle();
    uart_puts("pll bus/gate/peri");
    trace_word(REG(BUS));
    trace_word(REG(GATE));
    trace_word(REG(0x020020a0));
    uart_puts("\r\nphy");
    trace_word(REG(P(0)));
    trace_word(REG(P(4)));
    trace_word(REG(P(0x14)));
    uart_puts("\r\n");
    update(P(0x20), 0, 0x20);
    update(P(0x30), 0, 2);
    update(P(0x202c), 0, 2);
    update(P(0x30), 0, 0x10000);
    // DDR3 clock = 24 MHz * (N + fraction) / mux divisor / 2.
    // 480 MHz uses 80 / 2, 933 MHz uses 77.75 / 1.
    update(P(4), 0x7ffffff0, fast ? 0x600004d0 : 80 << 4);
    update(P(0x14), 0xa7ff0000, 0xa7000000);
    update(P(0x14), 0, 1);
    uart_puts("locking\r\n");
    if (!lock_ddr())
        return 0;
    update(P(0x1c), 0x307, fast ? 0x88000000 : 0x88000001);
    settle();
    return 1;
}

static const u32 modes[][4] = {{0x1940, 0x42, 8, 0}, {0x1f14, 0x42, 0x20, 0}};

static int commit(void)
{
    REG(C(0x320)) = 1;
    return wait_for(C(0x324), 1, 1);
}

static int controller(int fast)
{
    const u32 *mode=modes[fast];
    // ADDRMAP0..8, ten column bits, three bank bits and thirteen row bits.
    static const u32 map[] = {
        0x1f1f, 0x70707, 0, 0x1f000000, 0x1f1f,
        0x06060606, 0x06060606, 0x606, 0x3f3f
    };
    // 480 and 933 MHz controller profiles. DRAMTMG7 is reserved for this type.
    static const u32 timing[][15] = {{
        0x090c100a, 0x2020d, 0x03040407, 0x400c, 0x04020304,
        0x03030302, 0x02020004, 0, 0x04041002, 0x20208,
        0xe0c05, 0x440c021c, 8, 0x0a100002, 4
    }, {
        0x0e181f12, 0x40419, 0x0507050b, 0x400c, 0x07020507,
        0x05050504, 0x02020006, 0, 0x04041005, 0x20208,
        0xe0c05, 0x440c021c, 8, 0x0a100002, 4
    }};
    update(COM+0x500, 0xf0, 0x02000030);
    REG(COM+12) = 0x8000;
    update(C(0x250), 0xff0c, 0x300c);
    update(C(0x254), 0x770000ff, 0x330000ff);
    update(C(0x270), 0xffff, 0x110);
    update(C(0x264), 0xff00ffff, 0x1f000030);
    update(COM+8, 0xff0000, 0x1f0000);
    REG(C(0x38)) = 0;
    REG(CTL) = 0xc1041401;
    REG(C(0x244)) = 0x201;
    REG(COM) = REG(COM+4) = 0x80000001;
    for (u32 i = 0; i < COUNT(map); ++i)
        REG(C(0x200 + 4*i)) = map[i];
    update(C(0xd0), 0xc0000fff, 0x187);
    REG(C(0xd4)) = 0x1f20000;
    update(C(0xd8), 0xff0f, 0x1705);
    REG(C(0x1b0)) = 0;
    for (u32 bank = 0; bank <= 4; ++bank) {
        if (bank == 1)
            continue;
        u32 b = CTL + bank * 0x1000;
        REG(b+0x240) = 0x06000400;
        for (u32 i = 0; i < COUNT(timing[0]); ++i)
            if (i != 7)
                REG(b+0x100+4*i) = timing[fast][i];
        REG(b+0xdc) = (mode[0] << 16) | mode[1];
        REG(b+0xe0) = mode[2] << 16;
        update(b+0xf4, 0xfff, 0xccf);
        REG(b+0x190) = fast ? 0x028b8404 : 0x02868401;
        REG(b+0x194) = 0x100202;
        REG(b+0x1b4) = fast ? 0xb04 : 0x601;
        REG(b+0x64) = fast ? 0x3800a4 : 0x1d0054;
        update(b+0x180, 0, 0xc0000000);
    }
    update(C(0x1a0), 0xff, 0xc0000003);
    update(C(0x60), 0, 1); // hold refresh until mode registers are written
    REG(C(0x320)) = 0;
    REG(C(0x1b0)) = 0;
    return commit();
}

static void latch(void)
{
    update(P(0x2000), 0, 4);
    update(P(0x2000), 4, 0);
    update(P(0xc4), 0x80, 0);
    update(P(0xc4), 0, 0x80);
    settle();
}

#ifdef DDR_CAL
#include "ddr_cal.h"
#endif

static void pads(int fast)
{
    // Lume's address/command pin permutation and per-bit receive/transmit taps.
    static const u32 pins[] = {0x0304060c, 0x07010002, 0x090a0b08, 0x0f0e0d05,
                               0x13151610, 0x17111214, 0x1918};
    static const u32 taps[2][6] = {
        {0x17181411, 0x1e221622, 0x3a11, 0x171a1010, 0x2121161c, 0x20},
        {0x18181819, 0x1b0e1518, 0x3a19, 0x10181010, 0x160e0c16, 0x20}
    };
    REG(COM+12) = 0x8100;
    REG(P(0x20)) = 0x01ff2f70;
    REG(P(0x20)) = 0x01ff6f70;
    update(P(0x30), 0, 0xf7);
    update(P(0x202c), 0, 2);
    update(P(0x80), 0xf0, 0x12);
    update(P(0x2024), 0x4000e000, 0x4000);
    for (u32 i = 0; i < 4; ++i)
        update(P(0x4028 + i*0x1000), 0x1f3fff, 0x503f0);
    update(P(0xc4), 0, 0x60);
    update(P(0x3064), 0x7ff, 0xd3);
    update(P(0x3060), 0x7ff, 0xd3);
    for (u32 i = 0; i < 4; ++i)
        update(P(0x2010+4*i), 0x7f00071, 0x4000000);
    REG(P(0x50)) = 0x3fffffff;
    for (u32 i = 0; i < COUNT(pins); ++i)
        REG(P(0x90+4*i)) = pins[i];
    for (u32 group = 0; group < 0x1000; group += 0x400) {
        u32 ca = P(0x3000+group);
        for (u32 i = 0; i < 12; i += 4) {
            update(ca+i, i ? 0x1ff000 : 0x31ff000, 0x1cc000);
            update(ca+i, 0, 3);
        }
        for (u32 lane = 0; lane < 4; ++lane) {
            u32 pad = P(0x4000+group+lane*0x1000);
            update(pad, 0x35ff000, lane < 2 ? 0x588000 : 0x500000);
            update(pad, 0, 3);
            update(pad+4, 0x700ff00, lane < 2 ? 0x4400 : 0);
        }
        update(ca+0x24, 0x1f31, 0);
        update(ca+0x20, 0x7f00, fast ? 0x1e00 : 0x1800);
    }
    REG(P(0xb0)) = 0x3210;
    REG(P(0x54)) = 15;
    for (u32 lane = 0; lane < 2; ++lane) {
        u32 b = P(0x4000+lane*0x1000);
        for (u32 i = 0; i < 6; ++i)
            REG(b+0x60+i*4+(i>=3 ? 4 : 0)) = taps[lane][i];
        update(b+0x40, 0x1ff, fast ? 0x98 : 0xa0);
        update(b+0x44, 0x1ff, 0x94);
        REG(b+0x48) = 0;
        update(b+0x4c, 0x3f, fast ? 0x1c : 0x13);
        update(b+0x50, 0x3f, fast ? 0x1c : 0x13);
    }
#ifdef DDR_CAL
    if (fast) apply_cal();
#endif
    latch();
    update(P(0x202c), 0, 0x20);
    settle();
    update(P(0x202c), 0x20, 0);
    REG(P(0x30)) = 0x1f7f7;
    REG(P(0x20)) = 0x1ff6f70;
}

static int start_dfi(int fast)
{
    const u32 *mode=modes[fast];
    REG(C(0x320)) = 0;
    REG(C(0x1b0)) = 1;
    REG(C(0x1b0)) = 0x21;
    if (!commit() || !wait_for(C(0x1bc), 1, 1))
        return 0;
    update(P(0x202c), 0, 5);
    settle();
    update(P(0x202c), 4, 0);
    REG(C(0x320)) = 0;
    REG(C(0x1b0)) = 1;
    update(C(0x30), 0x20, 0);
    if (!commit() || !wait_for(C(4), 7, 1))
        return 0;
    REG(C(0x320)) = 0;
    REG(C(0x1b0)) = 0;
    if (!commit())
        return 0;
    for (u32 i = 0; i < COUNT(modes[0]); ++i) {
        if (!wait_for(C(0x18), 1, 0))
            return 0;
        REG(C(0x14)) = mode[i];
        u32 cmd = (i << 12) | 0xf0;
        REG(C(0x10)) = cmd;
        REG(C(0x10)) = cmd | 0x80000000;
        if (!wait_for(C(0x10), 0x80000000, 0))
            return 0;
    }
    REG(C(0x320)) = 0;
    update(C(0x60), 1, 0);
    return commit();
}

static int train(int fast)
{
    const u32 *mode=modes[fast];
    update(P(0x20), 0, 0x1000);
    for (u32 i = 0; i < 4; ++i)
        update(P(0x4028+i*0x1000), 0x1f3fff, 0x50100);
    update(P(0xc4), 0, 4);
    u32 b = P(0x1000);
    update(b+0x30, 15, 0x10001);
    for (u32 i = 0; i < COUNT(modes[0]); ++i)
        update(b+0x1c+4*i, 0xffff, mode[i]);
    update(b+0x48, 0, fast ? 0x7000000 : 0x4000000);
    update(b+0x4c, 0xffff, 0xc04);
    update(b+0x54, 0xff000000, 0x4000000);
    update(b+0x64, 0xff, fast ? 8 : 5);
    update(b+0x7c, 0x3f00, fast ? 0xb00 : 0x600);
    update(b+0x3c, 0x221fffff, 0x221f2e40);
    update(b+0x80, 0xffff0000, 0x320000);
    update(P(0x80), 0, 1);
    update(b+0x34, 0xf0f, 0x301);
    update(b+0x34, 0, 0x1100000);
    int done = wait_for(b+0x34, 0x80000000, 0x80000000);
    // The two active byte lanes have separate error flags.
    if (REG(b+0x40) & 3)
        done = 0;
    update(b+0x34, 0x1100000, 0);
    update(P(0x80), 1, 0);
    update(P(0x30), 0x101, 0);
    update(b+0x34, 0xf0f, 0);
    update(P(0x20), 0x1000, 0);
    for (u32 i = 0; i < 4; ++i)
        update(P(0x4028+i*0x1000), 0x7fff, 0x300);
    latch();
    return done;
}

static u32 location(u32 i)
{
    if (i == 0)
        return 0x40000000;
    if (i == 1)
        return 0x47fffffc;
    return 0x40000000 + (1u << i);
}

static int memory(void)
{
    // Keep every location live until readback to expose stuck address lines.
    for (u32 pass = 0; pass < 2; ++pass) {
        u32 salt = pass ? 0x55aa55aa : 0xaa55aa55;
        for (u32 i = 0; i < 27; ++i) {
            u32 addr = location(i);
            REG(addr) = addr ^ salt;
        }
        settle();
        for (u32 i = 0; i < 27; ++i) {
            u32 addr = location(i);
            if (REG(addr) != (addr ^ salt))
                return 0;
        }
    }
    return 1;
}

static void initialize(int fast)
{
#if defined(DDR_CAL) || defined(DDR_SAFE)
    int retry=stage_status!=0;
#else
    int retry=0;
#endif
    stage_status = 0x45470401;
    if (!fast && !retry && (uart_init() || uart_puts("DDR3 start\r\n")))
        return;
    stage_status = 0x45470402;
    if (!clocks(fast))
        return;
    uart_puts("controller\r\n");
    stage_status = 0x45470403;
    if (!controller(fast))
        return;
    uart_puts("pads\r\n");
    pads(fast);
    uart_puts("dfi\r\n");
    stage_status = 0x45470404;
    if (!start_dfi(fast))
        return;
    uart_puts("train\r\n");
    stage_status = 0x45470405;
    if (!train(fast))
        return;
    update(0x03606014, 0, 0x80000000);
    settle();
    stage_status = 0x45470406;
    uart_puts("DDR3 trained\r\n");
#ifdef DDR_CAL
    // Uncalibrated seeds may fail even a short test. No DRAM users until
    // the final address and mixed-data checks have both succeeded.
    if (fast) return;
#endif
    if (!memory()) {
#ifdef E907_SPLASH
        uart_puts("DDR address failure\r\n");
#endif
        return;
    }
    stage_status = 0x45470400;
    uart_puts("DDR3 address test OK\r\n");
}


void stage1(void)
{
#ifdef DDR933
    // Four sweeps of 32 blocks. Every fill finishes before any readback.
    // Only invoke from SRAM immediately after the two-stage retraining.
    u32 step=REG(0x49bf4);
    if (step) {
        stage_status=0x45470420;
        if (step>128 || REG(GATE)!=0x10001 || (REG(C(4))&7)!=1 ||
            (REG(P(4))&0x7ffffff0)!=0x600004d0 || (REG(P(0x1c))&0x307) ||
            (REG(P(0x1040))&3)) return;
        --step;
        u32 first=0x40000000+((step&31)<<22);
        u32 salt=step<64 ? 0x555aaaa5 : 0xaaa5555a;
        for (u32 addr=first; addr<first+0x400000; addr+=4) {
            u32 val=((addr>>2)*0x9e3779b1u)^salt;
            if (!(step&32)) REG(addr)=val;
            else if (REG(addr)!=val) {
                stage_status=addr;
                return;
            }
        }
        // Only the final successful readback may launch the embedded stage.
        stage_status=step==127 ? 0x45470400 : 0x45470421;
        return;
    }
#endif
    initialize(0);
#if defined(DDR_CAL) || defined(DDR_SAFE)
    if (stage_status==0x45470406) {
        uart_puts("DDR retry 480 MHz\r\n");
        update(GATE,0x10000,0);
        initialize(0);
    }
    if (stage_status!=0x45470400) return;
#endif
#ifdef DDR_CAL
    int saved=saved_profile();
    if (!saved) defaults();
    uart_puts(saved ? "DDR factory record\r\n" : "DDR auto calibration\r\n");
    uart_puts("DDR3 933 MHz\r\n");
    initialize(1);
    if (stage_status==0x45470406 && (saved ? center_lanes() : measure()) && memory() &&
        !probe(16384)) {
        stage_status=0x45470400;
        uart_puts("DDR3 address test OK\r\n");
        report_cal();
        uart_puts("DDR validated 933 MHz\r\n");
        return;
    }
    uart_puts("DDR fallback 480 MHz\r\n");
    update(GATE,0x10000,0);
    initialize(0);
#elif defined(LAB_CARD) || defined(DDR_SAFE)
    /* Mixed-data RAM copies exposed intermittent bit flips at 933 MHz. */
    if (stage_status==0x45470400) uart_puts("DDR3 keep 480 MHz\r\n");
#elif defined(DDR933) || defined(FAST_BOOT)
    if (stage_status!=0x45470400) return;
    uart_puts("DDR3 933 MHz\r\n");
    initialize(1);
#ifdef DDR933
    if (stage_status==0x45470400) stage_status=0x45470422;
#endif
#endif
}
