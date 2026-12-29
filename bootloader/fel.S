/* SPDX-License-Identifier: GPL-2.0-only */
.syntax unified
.arm
.section .entry, "ax", %progbits
.global fel_entry
.type fel_entry, %function
fel_entry:
    /* FEL calls this as a subroutine. Keep the ROM's CPU mode and stack. */
    mov     r2, sp
    ldr     sp, =stack_top
    push    {r2, lr}
    ldr     r0, =bss_start
    ldr     r1, =bss_end
    mov     r2, #0
1:
    cmp     r0, r1
    strlo   r2, [r0], #4
    blo     1b
#ifdef STAGE2
    adr     r0, fel_entry      /* actual entry address from PC */
    mov     r1, sp             /* stack after saving ROM context */
    bl      stage2
#else
    bl      stage1
#ifdef CHAIN
    bl      chain
#endif
#endif
    dsb     sy
    pop     {r2, lr}
    mov     sp, r2
    bx      lr
.size fel_entry, . - fel_entry
.ltorg
.section .note.GNU-stack, "", %progbits

#ifdef CHAIN
.section .payload, "a", %progbits
.balign 4
.incbin "stage2.bin"
#endif
