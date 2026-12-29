/* SPDX-License-Identifier: GPL-2.0-only */
OUTPUT_ARCH(arm)
ENTRY(fel_entry)
MEMORY {
    RAM (rwx) : ORIGIN = DEFINED(dram_stage) ? 0x44000000 : 0x48000,
                LENGTH = DEFINED(ddr_test) ? 8192 : 4096
}
PHDRS {
    code PT_LOAD FLAGS(5);
    state PT_LOAD FLAGS(6);
}
stack_top = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS {
    .text : {
        KEEP(*(.entry))
        *(.text .text.* .rodata .rodata.*)
    } > RAM :code
    .payload : ALIGN(4) {
        payload_start = .;
        KEEP(*(.payload))
        payload_end = .;
    } > RAM :code
    ASSERT(SIZEOF(.payload) <= 0xbf8, "payload overlaps stage2 nonce")
    .data : { *(.data .data.*) } > RAM :state
    ASSERT(. <= stack_top - 1032, "image overlaps mailbox")
    .bss stack_top - 1028 (NOLOAD) : {
        bss_start = .;
        *(.bss .bss.* COMMON)
        bss_end = .;
    } > RAM :state
    ASSERT(fel_entry == ORIGIN(RAM), "wrong FEL entry")
    ASSERT(stage_status == stack_top - 1028, "host status address changed")
    ASSERT(bss_end == stack_top - 1024, "FEL state overlaps stack")
}
