/* SPDX-License-Identifier: GPL-2.0-only */
/* One-way FEL launch. Copy only the linked bytes from reset onward.
 * The compressed variant reserves the top 256 bytes of FEL SRAM for stack. */
.syntax unified
.arm
.text
.global fel_reset
fel_reset:
    mrc p15, 0, r0, c1, c0, 0
    tst r0, #5
    bxne lr
    cpsid if
    ldr r0, =0x02003304
    ldr r1, [r0]
    bic r1, r1, #(1<<24)
    str r1, [r0]
    dsb sy
#ifdef FEL_LZ4
    ldr sp, =0x4c000
    bl expand
    cmp r0, #1
    bne .
#else
    adr r0, body
    ldr r1, =0x40b00
    ldr r2, =body_size
1:
    ldr r3, [r0], #4
    str r3, [r1], #4
    subs r2, r2, #4
    bne 1b
#endif
    dsb sy
    mov r0, #0
    mcr p15, 0, r0, c7, c5, 0
    dsb sy
    isb
    ldr pc, =0x40b00
.ltorg
#ifdef FEL_LZ4
.section .rodata
.global body, end
body:
.incbin "body.lz4"
end:
.balign 4,0
#else
body:
#ifdef SD_ONLY
.incbin "ddr-card.raw", 0xb00
#else
.incbin "ddr-selector.raw", 0xb00
#endif
.balign 4,0
end:
.equ body_size, end - body
#endif
.section .note.GNU-stack, "", %progbits
