// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <linux/mii.h>
#include <linux/sockios.h>
#include <net/if.h>
#include <string.h>
#include <sys/ioctl.h>

typedef struct {
    unsigned address, id, test, loopback, status;
    int valid;
} Phy;

// Read only standard registers on the attached PHY. Never change the MDIO
// page, restart negotiation or enable transmitter test signals.
static inline int read_phy(int fd, const char *name, unsigned speed, Phy *phy)
{
    struct ifreq req = {0};
    struct mii_ioctl_data data = {0};
    const int regs[] = {MII_PHYSID1, MII_PHYSID2, MII_BMCR, MII_CTRL1000, MII_BMSR, MII_STAT1000};
    unsigned val[32] = {0};
    *phy = (Phy){0};
    if (strlen(name) >= IFNAMSIZ) return -1;
    strcpy(req.ifr_name, name);
    for (unsigned i = 0; i < sizeof(regs)/sizeof(*regs); ++i) {
        int reg = regs[i];
        data.reg_num = reg;
        memcpy(&req.ifr_ifru, &data, sizeof(data));
        if (ioctl(fd, i ? SIOCGMIIREG : SIOCGMIIPHY, &req) < 0) return -1;
        memcpy(&data, &req.ifr_ifru, sizeof(data));
        val[reg] = data.val_out;
        if (reg == MII_PHYSID2) {
            phy->address = data.phy_id;
            phy->id = (val[2] << 16) | val[3];
            if (phy->id != 0x7b744412) return 1;
        }
        if (reg == MII_BMSR) {
            phy->test = val[9] >> 13;
            phy->loopback = !!(val[0] & BMCR_LOOPBACK);
            if (speed != 1000 || !(val[0] & BMCR_ANENABLE) ||
                !(val[1] & BMSR_ANEGCOMPLETE) || !(val[1] & BMSR_LSTATUS) ||
                phy->loopback || phy->test) return 0;
        }
    }
    phy->status = val[MII_STAT1000];
    phy->valid = !(phy->status & LPA_1000MSFAIL);
    return 0;
}
