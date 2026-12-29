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
.size reset, . - reset
.ltorg
.section .note.GNU-stack, "", %progbits
