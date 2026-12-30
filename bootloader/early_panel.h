// SPDX-License-Identifier: GPL-2.0-only
#pragma once
// Optional scheduler only. No pin ownership, waiting or bus activity here.
// Poll from spare work slots. Drop unfinished work at Linux handoff.
enum panel_event { IDLE, RESET_LOW, RESET_HIGH, SLEEP_OUT, PANEL_READY };
struct panel_schedule {
    unsigned last;
    enum panel_event phase;
};

static inline enum panel_event panel_poll(struct panel_schedule *p, unsigned ticks)
{
    unsigned ms;
    switch (p->phase) {
    case IDLE: ms=0; break;
    case RESET_LOW: ms=20; break;
    case RESET_HIGH: ms=150; break;
    case SLEEP_OUT: ms=120; break;
    default: return IDLE;
    }
    if (ticks-p->last < 24000*ms) return IDLE;
    p->last=ticks;
    return ++p->phase;
}
