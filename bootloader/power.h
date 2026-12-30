// SPDX-License-Identifier: GPL-2.0-only
// T153 first power-up, observed in an offline MMIO trace. CPU0 is running.
// Require reset values, known timing defaults and no unrelated requests.
static int sequence_ready(void)
{
    return LUME_READ(0x07051100)==0xaa160001 && LUME_READ(0x07051140)==24 && LUME_READ(0x07051144)==24;
}

static int enable_sequence(void)
{
    unsigned i;
    if (LUME_READ(0x07051100)!=0 || LUME_READ(0x07051140)!=2 || LUME_READ(0x07051144)!=1 ||
        LUME_READ(0x07051070)!=0x31 || LUME_READ(0x07051080)!=1) return 0;
    for (i=1; i<4; i++) {
        unsigned offset=4*i;
        if (LUME_READ(0x07051070+offset)!=0x32 || LUME_READ(0x07051050+offset)!=255 ||
            LUME_READ(0x07050070+offset)!=0 ||
            LUME_READ(0x07051080+offset)!=1) return 0;
    }
    LUME_WRITE(0x07051144, 24);
    LUME_WRITE(0x07051140, 24);
    LUME_BARRIER();
    if (LUME_READ(0x07051144)!=24 || LUME_READ(0x07051140)!=24) return 0;
    LUME_WRITE(0x07051100, 0x16aa0000);
    LUME_WRITE(0x07051100, 0xaa160001);
    LUME_BARRIER();
    return sequence_ready();
}
