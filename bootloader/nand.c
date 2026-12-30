// SPDX-License-Identifier: GPL-2.0-only
// T153 SPI0, PC0..5. Returning FEL helper with a fixed DRAM mailbox.
#ifdef DDR_CAL
// Keep the one-way FEL rehearsal within its 16 KiB SRAM window.
#pragma GCC target("thumb")
#endif
typedef unsigned int u32;
typedef unsigned char u8;
#define REG(a) (*(volatile u32 *)(a))
#define SPI(x) REG(0x04025000+(x))
#define BYTE(x) (*(volatile u8 *)(0x04025000+(x)))
#define BUS REG(0x02002f04)
#define CLK REG(0x02002f00)
#define MUX REG(0x03604180)
#define PULL REG(0x036041b0)
#define START (1u<<31)
#ifdef DDR_CAL
// The boot record uses the single-lane reader even in quad loader builds.
#undef NAND_BENCH
#undef SPI_TRIAL
#endif
#ifdef NAND_BOOT
#include "selection.h"
#else
volatile u32 stage_status;
#endif

#ifdef NAND_BENCH
// Low bit selects /2, bit 1 enables 1-1-4 cache reads. No flash setting writes.
#ifdef PERF_LAUNCH
#define REQUEST 2u
#else
#define REQUEST REG(0x44012ff8)
#endif
#endif

static int wait_clear(volatile u32 *reg, u32 mask)
{
    for (u32 i=0; i<100000; ++i)
        if (!(*reg & mask)) return 1;
    return 0;
}

#ifdef SPI_TRIAL
#include "spi_trial.h"
#define CONTROL trial_control()
#else
#define CONTROL 0x2104
#endif

// Hardware CS, mode 0, discard echoes while sending the command.
static int transfer(const u8 *tx, u32 count, u8 *rx, u32 length)
{
    SPI(0x14)=~0u;
    SPI(0x30)=count+length;
    SPI(0x34)=count;
#ifdef NAND_BENCH
    // STC includes opcode, column and eight dummy clocks. Only RX is quad.
    SPI(0x38)=count | (tx[0]==0x6b ? 1u<<29 : 0);
#else
    SPI(0x38)=count;
#endif
    for (u32 i=0; i<count; ++i) BYTE(0x200)=tx[i];
    SPI(8)=START|CONTROL;
    if (!wait_clear(&SPI(8),START) || (SPI(0x1c)&255)!=length) return 0;
#ifdef NAND_BOOT
    if (length==64) {
        typedef u32 fifo_word __attribute__((may_alias));
        for (u32 i=0; i<16; ++i) ((fifo_word *)rx)[i]=SPI(0x300);
        return 1;
    }
#endif
    for (u32 i=0; i<length; ++i) rx[i]=BYTE(0x300);
    return 1;
}

static int feature(u8 addr,u8 *value)
{
    return transfer((u8[]){0x0f,addr},2,value,1);
}

#ifdef NAND_BOOT
static int cache_line(u32 col, u8 *data)
{
    u8 op=3;
#ifdef NAND_BENCH
    if (REQUEST&2) op=0x6b;
#endif
    return transfer((u8[]){op,col>>8,col,0},4,data,64);
}
#endif

static int page_read(u32 page, u8 *data)
{
    if (page >= 2048*64) return 4;
#ifdef DDR_CAL
    static const u8 load[]={0x13,0,14,0};
    if (page!=0x700000/2048 || !transfer(load,4,0,0)) return 4;
#else
    if (!transfer((u8[]){0x13,page>>16,page>>8,page},4,0,0)) return 4;
#endif
    u8 status;
    for (u32 i=0;; ++i) {
        if (i==1000 || !feature(0xc0,&status)) return 5;
        if (!(status&1)) break;
    }
    if ((status&0x30)==0x20) return 6;
#ifdef NAND_BOOT
    // UBI reserves pages 0 and 1 of every eraseblock for its two headers.
    // The scan only consumes 64 bytes and the spare area's marker.
#ifdef DDR_CAL
    static const u8 marker[]={3,8,0,0};
    if (!transfer(marker,4,data+2048,1) ||
        data[2048]!=0xff) return 7;
#else
    if ((page&63)<2) {
        if (!transfer((u8[]){3,8,0,0},4,data+2048,1)) return 7;
        return cache_line(0,data) ? 0 : 7;
    }
#endif
#ifdef SPI_TRIAL
    if (TRIAL_DMA) return trial_page(data);
#endif
    for (u32 col=0; col<2048; col+=64)
        if (!cache_line(col,data+col)) return 7;
#else
    for (u32 col=0; col<2176; col+=32)
        if (!transfer((u8[]){3,col>>8,col,0},4,data+col,32)) return 7;
#endif
    return 0;
}

#ifdef BOOT0_UPDATE
#include "boot0_update.h"
#endif

static int execute(u8 *data)
{
    if (!transfer((u8[]){0x9f,0},2,data,5)) return 2;
    for (int i=0; i<3; i++)
        if (!feature(0xa0+16*i,data+5+i)) return 3;
#ifdef NAND_BOOT
    if (data[0]!=0xef || data[1]!=0xaa || data[2]!=0x22 ||
        (data[6]&0xfe)!=0x18 || (data[7]&3)) return 0;
#ifdef NAND_BENCH
    // WP-E disables quad access. Leave all protection settings alone.
    if ((REQUEST&2) && (data[5]&2)) return 0;
#endif
#ifdef DDR_CAL
    return page_read(0x700000/2048,data)==0;
#elif defined(AUDIT)
    return audit_ubi(data,page_read);
#else
    return read_ubi(data,page_read);
#endif
#else
#ifdef BOOT0_UPDATE
    return boot0_request(data);
#else
    u32 first=REG(0x44001bf8);
    if (first==~0u) return 0;
    if (first>=512 || (first&15) || data[0]!=0xef || data[1]!=0xaa ||
        data[2]!=0x22 || (data[6]&0xfe)!=0x18 || (data[7]&3)) return 8;
    for (u32 i=0; i<16; ++i) {
        int rc=page_read(first+i,data+8+i*2176);
        if (rc) return rc;
    }
    return 0;
#endif
#endif
}

static int with_spi(u8 *dest)
{
    u32 bus=BUS, clk=CLK, mux=MUX, pull=PULL;
#ifdef DDR_CAL
    if ((bus&0x10001) && (bus!=0x10001 || !(clk&START) || (SPI(8)&START))) return 0;
#endif
#ifndef NAND_BOOT
    if (bus & 0x10001) return 255;
#endif
#ifdef NAND_BENCH
    if ((bus&0x10001) || REQUEST>3) return 0;
#ifdef SPI_TRIAL
    u32 rate=trial_clock();
    if (!rate) return 0;
    CLK=rate;
#else
    CLK=START|(REQUEST&1);
#endif
#elif defined(NAND_BOOT)
    CLK=START; // 24 MHz oscillator, no PLL change
#else
    CLK=START|5; // 4 MHz oscillator-derived module clock
#endif
    BUS=1;
    BUS=0x10001;
    SPI(4)=START|0x83;
#ifdef DDR_CAL
    int result=0;
#else
    int result=1;
#endif
    if (wait_clear(&SPI(4),START)) {
        SPI(4)=0x83;
        SPI(8)=0x2104;
        PULL=(pull & ~0xfffu)|0x555;
        MUX=(mux & 0xff000000)|0x333333;
#ifdef SPI_TRIAL
        result=0;
        if (CLK==rate && trial_start()) {
            result=execute(dest);
            trial_stop();
        }
#else
        result=execute(dest);
#endif
        MUX=mux;
        PULL=pull;
    }
    BUS=bus;
    CLK=clk;
    return result;
}

#ifdef NAND_BOOT
#ifdef DDR_CAL
int nand_params(byte *dest)
#else
int nand_bundle(byte *dest)
#endif
{
    return with_spi(dest);
}
#else
void stage1(void)
{
    stage_status=0x454708ff;
    stage_status=0x45470800+with_spi((u8 *)0x44100000);
}
#endif
