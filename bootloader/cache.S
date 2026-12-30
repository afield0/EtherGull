/* SPDX-License-Identifier: GPL-2.0-only */
/* ARMv7 Cortex-A7, one live core. No stack accesses during maintenance. */
.syntax unified
.arm
.text
/* r0 = 0 invalidate on entry, 1 clean and invalidate on exit.
 * Uses r1-r10. Finish inner caches before walking the next level. */
maintain:
    dsb sy
    mrc p15,1,r1,c0,c0,1
    ubfx r2,r1,#24,#3
    lsl r2,r2,#1
    mov r3,#0
1:  cmp r3,r2
    bhs 5f
    and r4,r1,#7
    cmp r4,#2
    blo 4f
    mcr p15,2,r3,c0,c0,0
    isb
    mrc p15,1,r4,c0,c0,0
    and r5,r4,#7
    add r5,r5,#4
    ubfx r6,r4,#3,#10
    clz r7,r6
    ubfx r8,r4,#13,#15
2:  mov r9,r6
3:  orr r10,r3,r8,lsl r5
    orr r10,r10,r9,lsl r7
    cmp r0,#0
    mcreq p15,0,r10,c7,c6,2
    mcrne p15,0,r10,c7,c14,2
    subs r9,r9,#1
    bpl 3b
    subs r8,r8,#1
    bpl 2b
    dsb sy
4:  add r3,r3,#2
    lsr r1,r1,#3
    b 1b
5:  bx lr

.global cache_run
.type cache_run,%function
cache_run:
    push {r4-r11,r12,lr}
    mrs r4,cpsr
    cpsid if
    mrc p15,0,r5,c1,c0,0
    mrc p15,0,r6,c2,c0,0
    mrc p15,0,r7,c2,c0,2
    mrc p15,0,r8,c3,c0,0
    mrc p15,2,r9,c0,c0,0
    mrc p15,0,r10,c1,c0,1
    push {r4-r11}
    mov r0,#0
    bl maintain
    ldr r1,[sp,#24]
    orr r1,r1,#64              /* SMP required for A7 data caching */
    mcr p15,0,r1,c1,c0,1
    isb
    mrc p15,0,r1,c1,c0,1
    tst r1,#64
    beq restore
    mcr p15,0,r0,c2,c0,2
    isb
    ldr r1,=0x44100000
    mcr p15,0,r1,c2,c0,0
    mov r1,#1
    mcr p15,0,r1,c3,c0,0
    mcr p15,0,r0,c8,c7,0
    dsb sy
    isb
    ldr r11,[sp,#4]
    orr r1,r11,#5
#ifdef DDR_SELECTOR
    /* The SRAM caller invalidated I-cache after verifying the copy.
     * Fetch the DDR workload through I-cache even on a cold ROM path.
     * The original control word in r11 restores the entry state. */
    orr r1,r1,#0x1000
#endif
    mcr p15,0,r1,c1,c0,0
    isb
    bl workload
    mov r0,#1
    bl maintain
    mcr p15,0,r11,c1,c0,0
    isb
restore:
    pop {r4-r11}
    mcr p15,0,r0,c8,c7,0
    mcr p15,0,r6,c2,c0,0
    mcr p15,0,r7,c2,c0,2
    mcr p15,0,r8,c3,c0,0
    mcr p15,2,r9,c0,c0,0
    mcr p15,0,r10,c1,c0,1
    dsb sy
    isb
    msr cpsr_c,r4
    pop {r4-r11,r12,pc}
.ltorg
.section .note.GNU-stack,"",%progbits
