/* SPDX-License-Identifier: GPL-2.0-only */
.section .rodata
.balign 4
.global rv_start,rv_end
rv_start:
.incbin "rv.bin"
.balign 4
rv_end:
.section .note.GNU-stack,"",%progbits
