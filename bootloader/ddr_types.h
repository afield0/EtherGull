// SPDX-License-Identifier: GPL-2.0-only
struct lane {
    u32 ref, phase, strobe, bits[2][2];
};
static struct lane cal[2];
static u32 ca_delay;
