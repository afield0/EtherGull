/* SPDX-License-Identifier: GPL-2.0-only */
.syntax unified
.arm
.text
    mov r3,sp
    ldr sp,=0x44051000
    push {r3-r11,lr}
/* Save the performance monitor state. CNTFRQ can be unset in FEL. */
    mrc p15,0,r4,c9,c12,0
    mrc p15,0,r5,c9,c12,1
    mrc p15,0,r6,c9,c13,0
    mrc p15,0,r7,c14,c0,0
    orr r0,r4,#1
    bic r0,r0,#8
    mcr p15,0,r0,c9,c12,0
    mov r0,#0x80000000
    mcr p15,0,r0,c9,c12,1
    isb
/* Time a dependency chain against the board's 24 MHz physical timer. */
    mov r1,#0x40000
    mrrc p15,0,r8,r9,c14
    mrc p15,0,r10,c9,c13,0
1:
.rept 16
    add r0,r0,#1
.endr
    subs r1,r1,#1
    bne 1b
    isb
    mrc p15,0,r11,c9,c13,0
    mrrc p15,0,r2,r3,c14
    sub r8,r2,r8
    sub r9,r11,r10
    tst r5,#0x80000000
    bne 2f
    mov r0,#0x80000000
    mcr p15,0,r0,c9,c12,2
    mcr p15,0,r6,c9,c13,0
2:
    mcr p15,0,r4,c9,c12,0
    isb
    ldr r0,=0x44050f00
    stm r0,{r4-r9}
    dsb sy
    pop {r3-r11,lr}
    mov sp,r3
    bx lr
.ltorg
.section .note.GNU-stack, "", %progbits
