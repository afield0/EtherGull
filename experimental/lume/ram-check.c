// SPDX-License-Identifier: GPL-2.0-only
// Touch every word in a private userspace buffer with changing nonzero patterns.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <sched.h>
#define WORDS (12U*1024*1024/4)
static volatile uint32_t buf[WORDS];

int main(void)
{
    unsigned errors = 0;
    for (uint32_t n=1;n<=40;n++) {
        uint32_t seed = 0x27d4eb2du*n;
        for (uint32_t i=0;i<WORDS;i++) buf[i] = (i * 0x9e3779b9u) ^ seed;
        for (uint32_t i=0;i<WORDS;i++) {
            uint32_t got = buf[i], expected = (i * 0x9e3779b9u) ^ seed;
            if (got != expected && errors++ < 5)
                printf("cpu%d pass %u word %x expected %08x got %08x reread %08x\n",
                       sched_getcpu(), n, i, expected, got, buf[i]);
        }
    }
    printf("480 MiB tested, %u errors\n",errors);
    return errors != 0;
}
