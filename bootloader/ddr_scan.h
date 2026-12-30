// SPDX-License-Identifier: GPL-2.0-only
// The hardware supplies commit_taps and probe. Tests simulate the same interface.
struct window { unsigned char run, width, last; };
static void sample(struct window *w, u32 tap, int fail)
{
    if (fail) w->run=0;
    else if (++w->run>w->width) {
        w->width=w->run;
        w->last=tap;
    }
}

static void defaults(void)
{
    ca_delay=13;
    for (u32 i=0;i<2;i++) {
        cal[i].ref=64;
        cal[i].phase=148;
        cal[i].strobe=28;
        for (u32 j=0;j<2;j++) {
            cal[i].bits[0][j]=0x18181818;
            cal[i].bits[1][j]=0x14141414;
        }
    }
}

static u32 middle(struct window w)
{
    return w.last-w.width/2;
}

// Measure the widest contiguous pass interval, including the intersection
// of all eight data bits. Do not assume every point between two passes works.
static int scan(u32 field,u32 lo,u32 hi,int deskew)
{
    struct window w[18];
    for (u32 i=0;i<18;i++) w[i]=(struct window){0,0,0};
    for (u32 tap=lo;tap<=hi;tap++) {
        for (u32 lane=0;lane<2;lane++) {
            if (!field) cal[lane].ref=tap;
            else if (field==1) cal[lane].phase=tap;
            else cal[lane].strobe=tap;
        }
        commit_taps();
        u32 bad=probe(1024);
        for (u32 i=0;i<16;i++) sample(&w[i],tap,bad&(1u<<i));
        sample(&w[16],tap,bad&255);
        sample(&w[17],tap,bad&0xff00);
    }
    for (u32 i=0;i<2;i++) {
        struct lane *l=&cal[i];
        struct window common=w[16+i];
        if (common.width<8) return 0;
        u32 center=middle(common);
        if (!field) l->ref=center;
        else if (field==1) l->phase=center;
        else l->strobe=center;
        if (!deskew) continue;
        // On T153 a +20 tap perturbation moved the two measured lane
        // centers by about -6 and +5 steps respectively. Correct the
        // relative bit offsets, then remeasure the common window.
        for (u32 b=0;b<8;b++) {
            int delta=(int)middle(w[i*8+b])-(int)center;
            int tap=field==1 ? 24+3*delta : 20-4*delta;
            if (tap<4 || tap>56) return 0;
            u32 *word=&l->bits[field-1][b/4];
            u32 shift=8*(b%4);
            *word=(*word&~(255u<<shift))|((u32)tap<<shift);
        }
    }
    commit_taps();
    return 1;
}

static int center_lanes(void)
{
    // Saved bit offsets and Vref are board-specific. Recheck common timing
    // against this boot's PHY state, even with a valid calibration record.
    return scan(1,112,184,0) && scan(2,3,53,0);
}

static int measure(void)
{
    return scan(0,1,126,0) && scan(1,112,184,1) && scan(2,3,53,1) &&
           center_lanes() && scan(0,1,126,0);
}
