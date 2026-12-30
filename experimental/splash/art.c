// SPDX-License-Identifier: GPL-2.0-only
// Generate a compact RGB565 stream in the same scan order as src/lcd.c.
#include "graphics.h"
#include <stdio.h>
static Surface s;
static void run(unsigned id, unsigned n)
{
#ifdef COMPACT
    if (n >= 64) {
        putchar(id*64+63);
        putchar(n/64);
        n %= 64;
    }
#endif
    if (n) putchar(id*64+n-1);
}

int main(void)
{
    enum { navy=0x0863, ice=0xefbf, mint=0x47d6, cyan=0x455f };
    rect(&s,0,0,WIDTH,HEIGHT,navy);
    for (int x=0; x<70; x++) {
        int y=131-(x*(140-x)*33)/4900;
        int h=14-x/5;
        rect(&s,120+x,y,1,h,mint);
        rect(&s,119-x,y,1,h,ice);
    }
    text_at(&s,14,165,4,ice,"ETHER");
    text_at(&s,134,165,4,mint,"GULL");
    for (int i=0; i<3; i++) rect(&s,99+16*i,230,10,4,i==0?cyan:mint);
#ifdef COMPACT
    const unsigned limit=255*64;
#else
    const unsigned limit=64;
#endif
    unsigned last=0, n=0;
    for (int x=WIDTH-1; x>=0; x--)
        for (int y=0; y<HEIGHT; y++) {
            const uint8_t *p=s.data+2*(y*WIDTH+x);
            unsigned color=p[0]*256+p[1];
            unsigned id=color==navy?0:color==ice?1:color==mint?2:3;
            if (n && (id!=last || n==limit)) {
                run(last,n);
                n=0;
            }
            last=id;
            n++;
        }
    run(last,n);
    return ferror(stdout);
}
