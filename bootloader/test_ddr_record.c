// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
typedef unsigned int u32;
#include "ddr_types.h"
#include "ddr_record.h"
// Simulate a split Vref window, skew in both directions and a bad high byte.
static int fault;
static void commit_taps(void) {}
static u32 probe(u32 count)
{
    assert(count==1024);
    u32 mask=0;
    for (int i=0;i<2;i++) {
        struct lane *l=&cal[i];
        if ((l->ref>10 && l->ref<40) || l->ref>90+2u*i ||
            (i && fault && (fault==2 || l->ref<86)))
            mask|=255u<<(8*i);
        for (int bit=0;bit<8;bit++) {
            int offset=bit==0 ? -1 : bit==1 ? 1 : 0;
            int shift=(bit%4)*8;
            int r=(l->bits[0][bit/4]>>shift)&255;
            int w=(l->bits[1][bit/4]>>shift)&255;
            int phase=(int)l->phase-148-offset+(r-24)/3;
            int strobe=(int)l->strobe-24-offset-(w-20)/4;
            if (phase < -12 || phase > 12 || strobe < -10 || strobe > 10)
                mask|=1u<<(bit+8*i);
        }
    }
    return mask;
}

#include "ddr_scan.h"
static void test_scan(void)
{
    defaults();
    assert(measure());
    assert(cal[0].ref==65 && cal[1].ref==66);
    for (int i=0;i<2;i++) {
        assert(cal[i].phase==148 && cal[i].strobe==24);
        assert(cal[i].bits[0][0]==0x18181b15 && cal[i].bits[1][0]==0x14141018);
    }
    cal[0].phase+=3;
    cal[1].strobe-=3;
    cal[0].ref=69;
    cal[1].ref=67;
    assert(center_lanes());
    assert(cal[0].phase==148 && cal[1].strobe==24);
    assert(cal[0].ref==69 && cal[1].ref==67);
    assert(cal[0].bits[0][0]==0x18181b15 && cal[1].bits[1][0]==0x14141018);
    for (fault=1;fault<=2;fault++) {
        defaults();
        assert(!measure());
    }
    puts("DDR split windows, lane centering, bit corrections and insufficient margin passed");
}

static u32 page[512], sid[4]={1,2,3,4};

static void seal(void)
{
    page[3]=0x5f0a6c39;
    u32 sum=0;
    for (int j=0;j<512;j++) sum+=page[j];
    page[3]=sum;
}

int main(void)
{
    test_scan();
    assert(!decode_record(page,sid));
    page[0]=0x746f6f62;
    page[1]=0x61726170;
    u32 *p=page+256;
    p[0]=933; p[1]=3; p[6]=0x30da; p[7]=0x800001;
    p[8]=0x1f14; p[9]=0x42; p[10]=0x20; p[30]=0x8207071;
    p[28]=0x9692; p[29]=0x1918; p[48]=0x4341; p[49]=0x92;
    for (int i=0;i<4;i++) {
        page[384+i]=sid[i];
        p[32+i]=0x11111111+i;
        p[40+i]=0x22222222+i;
    }
    seal();
    assert(decode_record(page,sid));
    assert(cal[0].ref==65 && cal[1].ref==67 && ca_delay==18);
    assert(cal[0].phase==146 && cal[1].strobe==25);
    assert(cal[0].bits[0][1]==0x22222223 && cal[1].bits[1][0]==0x11111113);
    for (int i=0;i<512;i++) {
        page[i]^=1;
        assert(!decode_record(page,sid));
        page[i]^=1;
    }
    for (int i=0;i<4;i++) {
        sid[i]^=1;
        assert(!decode_record(page,sid));
        sid[i]^=1;
    }
    int fields[]={0,1,6,7,8,9,10,28,29,30,32,35,40,43,48,49};
    for (unsigned i=0;i<sizeof fields/sizeof *fields;i++) {
        u32 *field=p+fields[i], old=*field;
        *field=~0u;
        seal();
        assert(!decode_record(page,sid));
        *field=old;
    }
    puts("DDR record checksum, chip binding, geometry and tap ranges passed");
}
