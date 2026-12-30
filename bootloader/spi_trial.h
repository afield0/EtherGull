// SPDX-License-Identifier: GPL-2.0-only
// Shared RAM mailbox, only for the separate SPI benchmark image.
#pragma once
#define TRIAL_BASE 0x440a0000u
#ifdef FAST_BOOT
#define TRIAL_CFG 100u
#else
#define TRIAL_CFG (*(volatile unsigned *)(TRIAL_BASE+0x2ff0))
#endif
#define TRIAL_DMA (TRIAL_CFG & 0x100u)
#define TRIAL_MHZ (TRIAL_CFG & 255u)
#define TRIAL_TUNED (TRIAL_CFG & 0x200u)
#define TRACE ((volatile unsigned *)(TRIAL_BASE+0x5000))
word trial_clock(void);
word trial_control(void);
int trial_start(void);
void trial_stop(void);
int trial_page(byte *dst);
