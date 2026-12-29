/* SPDX-License-Identifier: GPL-2.0-only */
/* ARM boot entry shared by the offline rehearsal and explicit Linux launch.
 * Caller must already have quiesced DMA and synchronized the payloads.
 * r0 = physical ARM zImage entry, r1 = physical DTB address. */
.syntax unified
.arm
.text
.global linux_entry
.type linux_entry, %function
linux_entry:
    mrc     p15, 0, r3, c1, c0, 0
    tst     r3, #5              /* refuse active MMU or data cache */
    bxne    lr
    mov     r3, r0
    mov     r2, r1
    mov     r0, #0
    mvn     r1, #0
    cpsid   if, #0x13
    dsb     sy
    mcr     p15, 0, r0, c7, c5, 0  /* synchronize freshly uploaded code */
    dsb     sy
    isb
    bx      r3
.size linux_entry, . - linux_entry
.section .note.GNU-stack, "", %progbits
