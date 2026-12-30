/* SPDX-License-Identifier: GPL-2.0-only */
.section .rodata.selector, "a", %progbits
.balign 4
.global selector_start, selector_end
selector_start:
.incbin "ddr-media.bin"
.balign 4,0
selector_end:
.section .note.GNU-stack, "", %progbits
