/* SPDX-License-Identifier: GPL-2.0-only */
OUTPUT_ARCH(arm)
ENTRY(probe)
SECTIONS {
    . = 0;
    .text : { KEEP(*(.entry)) *(.text .text.* .rodata .rodata.*) }
    .state : { *(.data* .bss* COMMON .got* .rel*) }
    ASSERT(probe == 0, "probe must start at offset zero")
    ASSERT(SIZEOF(.state) == 0, "probe must be self-contained")
    ASSERT(. <= 3072, "probe overlaps stack")
}
