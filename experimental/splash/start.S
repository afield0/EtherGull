/* SPDX-License-Identifier: GPL-2.0-only */
.section .text.start,"ax"
.global _start
_start:
    li sp,0x42010000
    call draw
1:  j 1b
.section .rodata
.global art, art_end
art:
.incbin "splash.rle"
art_end:
