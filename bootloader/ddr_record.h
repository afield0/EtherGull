// SPDX-License-Identifier: GPL-2.0-only
// One 2 KiB little-endian boot_param page, Lume T153 x16 only.
static int decode_record(const u32 *page, const volatile u32 *sid)
{
    const u32 *p=page+0x400/4;
    u32 sum=0x5f0a6c39;
    for (u32 i=0;i<512;i++)
        if (i!=3) sum+=page[i];
    if (page[0]!=0x746f6f62 || page[1]!=0x61726170 || sum!=page[3] ||
        p[0]!=933 || p[1]!=3 || p[6]!=0x30da || p[7]!=0x800001 ||
        p[8]!=0x1f14 || p[9]!=0x42 || p[10]!=0x20 || p[30]!=0x8207071 ||
        p[49]<0x84 || p[49]>0xb8) return 0;
    u32 any=0,all=~0u;
    for (u32 i=0;i<4;i++) {
        u32 id=page[0x600/4+i];
        if (id!=sid[i]) return 0;
        any|=id;
        all&=id;
    }
    if (!any || all==~0u) return 0;
    ca_delay=p[49]-128;
    for (u32 lane=0;lane<2;lane++) {
        struct lane *l=&cal[lane];
        l->phase=(p[28]>>(8*lane))&255;
        l->strobe=(p[29]>>(8*lane))&255;
        l->ref=(p[48]>>(8*lane))&255;
        if (l->phase<112 || l->phase>184 || l->strobe<3 ||
            l->strobe>53 || l->ref<16 || l->ref>112) return 0;
        for (u32 d=0;d<2;d++)
            for (u32 j=0;j<2;j++) {
                u32 value=p[(d ? 32 : 40)+2*lane+j];
                if (value&0xc0c0c0c0) return 0;
                l->bits[d][j]=value;
            }
    }
    return 1;
}
