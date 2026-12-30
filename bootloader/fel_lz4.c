// SPDX-License-Identifier: GPL-2.0-only
// FEL-only, one bounded LZ4 block. No DRAM or storage access.
typedef unsigned char byte;
extern const byte body[], end[];

static unsigned length(const byte **p, unsigned n)
{
    if (n==15) {
        unsigned next;
        do {
            if (*p==end) return 0x10000;
            next=*(*p)++;
            n+=next;
        } while (next==255);
    }
    return n;
}

int expand(void)
{
    byte *const start=(byte *)0x40b00;
    byte *out=start;
    const byte *p=body;
    while (p<end) {
        unsigned token=*p++, n=length(&p,token>>4);
        if (n>(unsigned)(end-p) || n>OUTPUT_SIZE-(unsigned)(out-start)) return 0;
        while (n--) *out++=*p++;
        if (p==end) return out==start+OUTPUT_SIZE;
        if (end-p<2) return 0;
        unsigned offset=p[0]+256*p[1];
        p+=2;
        if (!offset || offset>(unsigned)(out-start)) return 0;
        n=4+length(&p,token&15);
        if (n>OUTPUT_SIZE-(unsigned)(out-start)) return 0;
        while (n--) {
            *out=*(out-offset);
            ++out;
        }
    }
    return 0;
}
