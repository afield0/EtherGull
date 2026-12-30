/* SPDX-License-Identifier: GPL-2.0-only */
/* Secondary-only reset landing test. No stack, peripherals or Linux entry.
 * The host puts a fresh challenge in the last cache line of the page.
 * Never invoke via FEL exe on the boot CPU. */
.syntax unified
.arm
.section .entry, "ax", %progbits
.global probe
.global identify
.global parked
.type probe, %function
probe:
    cpsid if
    mrc p15, 0, r0, c0, c0, 5  /* MPIDR */
    mrc p15, 0, r1, c1, c0, 0  /* SCTLR */
identify:
    bic r2, r0, #0xff000000
    cmp r2, #1
    blo parked
    cmp r2, #3
    bhi parked
    tst r1, #5
    bne parked
    adr r3, probe
    add r3, r3, #0xfc0
    ldr r4, [r3,#20]
    cmp r2, r4
    bne parked
    ldr r4, [r3]
    cmp r4, #0
    beq parked
    ldr r5, [r3,#16]
    cmp r5, #0
    bne parked
    str r0, [r3,#4]
    str r1, [r3,#8]
    mvn r4, r4
    str r4, [r3,#12]
    dsb sy
    movw r5, #0x0101
    movt r5, #0x4547
    str r5, [r3,#16]
    dsb sy
    sev
parked:
    wfi
    b parked
.size probe, . - probe
.section .note.GNU-stack, "", %progbits
