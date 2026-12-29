// SPDX-License-Identifier: GPL-2.0-only
// Read-only FEL inspection of the existing boot volume. Each invocation
// reads part of the volume so USB returns between bounded SPI operations.
#include "selection.h"
volatile word stage_status;
#define REQUEST (*(volatile word *)0x44033bf8)
#define MAP ((unsigned short *)0x44020000)
#define BUFFER ((byte *)0x44100000)

int audit_ubi(byte *dest, read_page page)
{
    word request=REQUEST;
    if (request<2048) {
        if (request==57)
            for (word i=0; i<BLOCKS; ++i) MAP[i]=0;
        word end=request+64;
        return scan_ubi(MAP,dest,page,request,end<2048 ? end : 2048) ? 100 : 0;
    }
    word index=request-2048;
    if (index>=BLOCKS || MAP[index]<57 || MAP[index]>=2048) return 0;
    for (word i=0; i<62; ++i)
        if (page(MAP[index]*64+2+i,dest+2048*i)) return 0;
    return 100;
}

void stage1(void)
{
    stage_status=0x45470aff;
    if (*(volatile word *)0x44000bfc != 0x45470500) return;
    if (nand_bundle(BUFFER)==100) stage_status=0x45470a00;
}
