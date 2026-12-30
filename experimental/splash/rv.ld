/* SPDX-License-Identifier: GPL-2.0-only */
ENTRY(_start)
SECTIONS {
    . = 0x42000000;
    .text : { *(.text.start) *(.text*) *(.rodata*) *(.srodata*) }
    ASSERT(. < 0x42008000, "splash overlaps mailbox")
}
