/* SPDX-License-Identifier: GPL-2.0-only */
OUTPUT_ARCH(arm)
ENTRY(image_start)

/* Deliberately stay inside the factory NAND image's 64 KiB window. */
MEMORY {
    SRAM (rwx) : ORIGIN = 0x40000, LENGTH = 64K
}
PHDRS {
    code PT_LOAD FLAGS(5);
    state PT_LOAD FLAGS(6);
}
image_size = LENGTH(SRAM);
stack_top = ORIGIN(SRAM) + LENGTH(SRAM);
SECTIONS {
    .egon ORIGIN(SRAM) : { KEEP(*(.egon)) } > SRAM :code
    .text ORIGIN(SRAM) + 0xb00 : {
        KEEP(*(.entry))
        *(.text .text.*)
        *(.rodata .rodata.*)
    } > SRAM :code
    .data : { *(.data .data.*) } > SRAM :state
    .bss (NOLOAD) : ALIGN(4) {
        bss_start = .;
        *(.bss .bss.* COMMON)
        . = ALIGN(4);
        bss_end = .;
    } > SRAM :state
    ASSERT(SIZEOF(.egon) == 0x30, "wrong public header size")
    ASSERT(reset == ORIGIN(SRAM) + 0xb00, "wrong reset address")
    ASSERT(bss_end <= stack_top - 4096, "stage overlaps reserved stack")
}
