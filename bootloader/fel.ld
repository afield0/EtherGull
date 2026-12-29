/* SPDX-License-Identifier: GPL-2.0-only */
OUTPUT_ARCH(arm)
ENTRY(fel_entry)
MEMORY {
    RAM (rwx) : ORIGIN = DEFINED(perf_launch) ? 0x44080000 : DEFINED(audit_launch) ? 0x44030000 : DEFINED(sd_launch) ? 0x44010000 : DEFINED(linux_launch) ? 0x44001000 : (DEFINED(dram_stage) ? 0x44000000 : 0x48000),
                LENGTH = DEFINED(sd_launch) ? 16384 : DEFINED(ddr_test) ? 8192 : 4096
}
PHDRS {
    code PT_LOAD FLAGS(5);
    state PT_LOAD FLAGS(6);
}
stack_top = ORIGIN(RAM) + LENGTH(RAM);
stack_room = DEFINED(select_launch) ? 4096 : 1024;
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
    ASSERT(. <= stack_top - stack_room - 8, "image overlaps mailbox")
    .bss stack_top - stack_room - 4 (NOLOAD) : {
        bss_start = .;
        *(.bss .bss.* COMMON)
        bss_end = .;
    } > RAM :state
    ASSERT(fel_entry == ORIGIN(RAM), "wrong FEL entry")
    ASSERT(stage_status == stack_top - stack_room - 4, "host status address changed")
    ASSERT(bss_end == stack_top - stack_room, "FEL state overlaps stack")
}
