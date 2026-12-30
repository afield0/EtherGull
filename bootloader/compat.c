// SPDX-License-Identifier: GPL-2.0-only
// Reuse only explicitly pinned EtherGull kernels and the exact board DTB.
// The factory bootloader and its private runtime are never executed here.
#include "selection.h"
#include "compat_data.h"

static word value(const byte *p)
{
    return p[0] | (word)p[1]<<8 | (word)p[2]<<16 | (word)p[3]<<24;
}

static const struct pinned *match(const byte *p)
{
    if (value(p)!=0x52444e41 || value(p+4)!=0x2144494f) return 0;
    for (word i=0; i<sizeof(known)/sizeof(known[0]); i++)
        if (known[i].kernel==value(p+8)) return known+i;
    return 0;
}

word android_length(const byte *p)
{
    const struct pinned *image=match(p);
    return image ? image->size : 0;
}

int android_unpack(const byte *p, word n, byte *tree, byte *kernel)
{
    if (n<2048 || n>CAPACITY) return 0;
    const struct pinned *img=match(p);
    if (!img || img->size!=n) return 0;
    // Distinct kernel builds can have the same compressed length.
    word crc=~ubi_crc(p,n);
    while (img->kernel!=value(p+8) || img->crc!=crc || img->size!=n)
        if (++img==known+sizeof(known)/sizeof(known[0])) return 0;
    const byte *base=p+img->dt;
    word i=0, used=0;
    while (i<sizeof(recipe)) {
        if (sizeof(recipe)-i<12) return 0;
        word literal=value(recipe+i), start=value(recipe+i+4), count=value(recipe+i+8);
        i+=12;
        if (literal>sizeof(recipe)-i || literal>DIRECT_SIZE-used ||
            start>BASE_SIZE || count>BASE_SIZE-start || count>DIRECT_SIZE-used-literal) return 0;
        for (word j=0; j<literal; j++) tree[used++]=recipe[i++];
        for (word j=0; j<count; j++) tree[used++]=base[start+j];
    }
    if (used!=DIRECT_SIZE || CPU_LIMIT>=used || tree[CPU_LIMIT]!='4') return 0;
    tree[CPU_LIMIT]='0'+img->cpus;
    if (~ubi_crc(tree,used)!=img->tree_crc) return 0;
    copy_image(kernel,p+2048,img->kernel);
    return 1;
}
