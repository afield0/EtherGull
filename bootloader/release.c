// SPDX-License-Identifier: GPL-2.0-only
// Single-shot T153 bench release. Never point a secondary at a kernel or
// reuse its page. A timeout after issuing the request requires a board reset.
typedef unsigned int word;
volatile word stage_status;
#define REG(addr) (*(volatile word *)(addr))
#define BARRIER() __asm__ volatile("dsb sy" ::: "memory")
#define OK 0x45471100
#define LUME_READ(a) REG(a)
#define LUME_WRITE(a, v) (REG(a)=(v))
#define LUME_BARRIER() BARRIER()
#include "power.h"

void stage1(void)
{
    volatile word *report=(volatile word *)0x440d0b80;
    word id=report[0], nonce=report[1], mpidr, ctl;
    stage_status=OK+1;
    __asm__ volatile("mrc p15,0,%0,c0,c0,5":"=r"(mpidr));
    __asm__ volatile("mrc p15,0,%0,c1,c0,0":"=r"(ctl));
    if ((mpidr&0xffffff) || (ctl&5) || id<1 || id>3 || !nonce ||
        REG(0x44000bfc)!=0x45470500) return;
    word page=0x44200000+4096*id, index=id*4;
    volatile word *box=(volatile word *)(page+0xfc0);
    volatile word *entry=(volatile word *)(0x07050070+index);
    volatile word *state=(volatile word *)(0x07051050+index);
    volatile word *request=(volatile word *)(0x07051080+index);
    volatile word *cpu=(volatile word *)(0x09010060+index);
    report[2]=*state;
    report[3]=*request;
    report[4]=*cpu;
    stage_status=OK+2;
    if (*entry || *state!=255 || *request!=1 || *cpu!=0x20006 ||
        box[0]!=nonce || box[1] || box[2] || box[3] || box[4] || box[5]!=id) return;
    stage_status=OK+5;
    if (id==1 ? !enable_sequence() : !sequence_ready()) return;
    *entry=page;
    BARRIER();
    stage_status=OK+3;
    if (*entry!=page || *state!=255 || *request!=1) return;
    *request=0x10001;
    BARRIER();
    stage_status=OK+4;
    for (word n=0;n<2000000;n++) {
        if (!(*request&0x10000) && box[4]==0x45470101) {
            BARRIER();
            if ((box[1]&0xffffff)==id && !(box[2]&5) && box[3]==~nonce)
                stage_status=OK;
            break;
        }
    }
    report[5]=*state;
    report[6]=*request;
    report[7]=*cpu;
}
