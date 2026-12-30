/* SPDX-License-Identifier: GPL-2.0-only */
.syntax unified
.arm

/* Use an actual loadable section so objcopy includes the address gap.
 * The ARM linker computes the displacement to the first instruction. */
.section .egon, "ax", %progbits
.global image_start
image_start:
    b       reset
    .ascii  "eGON.BT0"
    .word   0x5f0a6c39          /* checksum placeholder */
    .word   image_size
    .word   header_end - image_start
    .word   0
    .word   image_start
    .word   image_start
    .word   0
    .word   0
    .ascii  "4.0\0"
header_end:

.section .entry, "ax", %progbits
.global reset
.type reset, %function
reset:
    cpsid   if, #0x13          /* select SVC before setting the banked SP */
#ifdef DIRECT_BOOT
    /* Lume RTC v201. Linux "efex" uses GPR6. U-Boot uses GPR2.
     * Consume only exact requests, before changing DDR, UART or clocks.
     * GPR7 holds the boot reason and must remain untouched. */
    ldr     r0, =0x07090100
    mov     r1, #0
    ldr     r2, [r0, #24]
    cmp     r2, #0x5a
    streq   r1, [r0, #24]
    moveq   r1, #1
    ldr     r2, [r0, #8]
    ldr     r3, =0x5aa5a55a
    cmp     r2, r3
    moveq   r2, #0
    streq   r2, [r0, #8]
    orreq   r1, r1, #2
    cmp     r1, #0
    beq     normal_boot
    dsb     sy
    tst     r1, #1
    ldrne   r2, [r0, #24]
    cmpne   r2, #0
    bne     normal_boot
    tst     r1, #2
    ldrne   r2, [r0, #8]
    cmpne   r2, #0
    bne     normal_boot
    mov     r0, #0x20           /* T153 BROM FEL entry, ARM state */
    bx      r0
normal_boot:
#endif
#ifdef FEL_CARD
    /* Dedicated development card. Re-enter ROM on every cold start. */
    mov     r0, #0x20
    bx      r0
#else
    ldr     sp, =stack_top
    ldr     r0, =bss_start
    ldr     r1, =bss_end
    mov     r2, #0
1:
    cmp     r0, r1
    strlo   r2, [r0], #4
    blo     1b
    bl      stage1
#ifdef DIRECT_BOOT
    bl      boot_sd
#endif
    dsb     sy
.global stopped
stopped:
    wfi
    b       stopped
#endif
.size reset, . - reset
.ltorg
.section .note.GNU-stack, "", %progbits
