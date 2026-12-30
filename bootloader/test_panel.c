// SPDX-License-Identifier: GPL-2.0-only
#include "early_panel.h"
#include <assert.h>
static void run(unsigned t)
{
    struct panel_schedule panel={0};
    assert(panel_poll(&panel,t)==RESET_LOW);
    assert(panel_poll(&panel,t+20*24000-1)==IDLE);
    assert(panel_poll(&panel,t+20*24000)==RESET_HIGH);
    assert(panel_poll(&panel,t+170*24000-1)==IDLE);
    // Late service must not shorten the subsequent sleep-out interval.
    assert(panel_poll(&panel,t+190*24000)==SLEEP_OUT);
    assert(panel_poll(&panel,t+310*24000-1)==IDLE);
    assert(panel_poll(&panel,t+310*24000)==PANEL_READY);
    assert(panel_poll(&panel,t+500*24000)==IDLE);
}
int main(void)
{
    run(0);
    run(0xfffffff0u);
}
