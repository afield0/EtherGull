// SPDX-License-Identifier: GPL-2.0-only
// One read-only sample of each Lume MAE0621A. No page changes or resets.
#include "../../src/phy.h"
#include <stdio.h>
#include <unistd.h>

static int sample(int fd, const char *name)
{
    char path[80];
    int speed = -1;
    snprintf(path, sizeof(path), "/sys/class/net/%s/speed", name);
    FILE *f = fopen(path, "r");
    if (f) {
        if (fscanf(f, "%d", &speed) != 1) speed = -1;
        fclose(f);
    }
    Phy phy;
    int rc = read_phy(fd, name, speed, &phy);
    if (rc < 0) return -1;
    printf("%s MDIO=%u id=%08x speed=%d test=%u loopback=%u ",
           name, phy.address, phy.id, speed, phy.test, phy.loopback);
    if (!phy.valid) {
        puts("no confirmed negotiated gigabit link");
        return rc;
    }
    unsigned s = phy.status;
    printf("reg10=%04x role=%s local_rx=%s remote_rx=%s idle_errors=%u%s\n",
           s, (s & LPA_1000MSRES) ? "master" : "slave",
           (s & LPA_1000LOCALRXOK) ? "OK" : "bad",
           (s & LPA_1000REMRXOK) ? "OK" : "bad",
           s & 255, (s & 255) == 255 ? "+" : "");
    return 0;
}

int main(void)
{
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) { perror("socket"); return 1; }
    int failed = 0;
    for (int i = 0; i < 2; ++i) {
        const char *name = i ? "eth1" : "eth0";
        int rc = sample(fd, name);
        if (rc < 0) perror(name);
        if (rc) failed = 1;
    }
    close(fd);
    return failed;
}
