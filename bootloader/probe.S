/* SPDX-License-Identifier: GPL-2.0-only */
.syntax unified
.arm
.section .entry, "ax", %progbits
.global probe
.type probe, %function
probe:
    mov     r2, sp
    adr     r3, probe
    add     sp, r3, #4096
    push    {r2, lr}
    bl      uart_banner
    pop     {r2, lr}
    mov     sp, r2
    bx      lr
.size probe, . - probe
.section .note.GNU-stack, "", %progbits
