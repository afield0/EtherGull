// SPDX-License-Identifier: GPL-2.0-only
// Fixed bench UBI layout. No raw MTD writes. Only usable in a maintenance boot.
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <mtd/ubi-user.h>

#define CAP (80 * 126976)
#define VOLUME "/dev/ubi0_4"
static unsigned char previous[CAP], candidate[CAP], live[CAP];

static void require(int ok, const char *why)
{
    if (!ok) {
        fprintf(stderr, "Boot volume check failed: %s\n", why);
        exit(1);
    }
}

static void property(const char *path, const char *expected)
{
    char buf[128] = {0};
    int fd = open(path, O_RDONLY);
    require(fd >= 0 && read(fd, buf, sizeof(buf)-1) > 0 && !strcmp(buf, expected), path);
    close(fd);
}

static void healthy(void)
{
    property("/sys/class/ubi/ubi0/mtd_num", "4\n");
    property("/sys/class/mtd/mtd4/name", "sys\n");
    property("/sys/class/mtd/mtd4/ecc_failures", "0\n");
    property("/sys/class/ubi/ubi0_4/name", "boot\n");
    property("/sys/class/ubi/ubi0_4/type", "dynamic\n");
    property("/sys/class/ubi/ubi0_4/reserved_ebs", "80\n");
    property("/sys/class/ubi/ubi0_4/usable_eb_size", "126976\n");
    property("/sys/class/ubi/ubi0_4/corrupted", "0\n");
    property("/sys/class/ubi/ubi0_4/upd_marker", "0\n");
}

static size_t load(const char *path, unsigned char *buf)
{
    int fd = open(path, O_RDONLY);
    require(fd >= 0, path);
    size_t used = 0;
    memset(buf, 0xff, CAP);
    while (used < CAP) {
        ssize_t n = read(fd, buf+used, CAP-used);
        require(n >= 0, path);
        if (!n) break;
        used += n;
    }
    char extra;
    require(read(fd, &extra, 1) == 0, "oversize input");
    close(fd);
    return used;
}

static uint32_t word(const unsigned char *p)
{
    return p[0] | p[1]<<8 | p[2]<<16 | (uint32_t)p[3]<<24;
}

static size_t image(const char *path, unsigned char *buf)
{
    size_t n = load(path, buf);
    require(n >= 20 && !memcmp(buf, "EG01", 4) && word(buf+8)==2, "NAND EG01 route");
    uint32_t d = word(buf+12), k = word(buf+16);
    require(d >= 40 && d <= 0x40000 && d <= n-20 && k == n-20-d && k >= 48, "sizes");
    require(!memcmp(buf+20, "\xd0\x0d\xfe\xed", 4) && __builtin_bswap32(word(buf+24)) == d, "DTB");
    require(word(buf+20+d+36)==0x016f2818 && word(buf+20+d+44)==k, "ARM zImage");
    uint32_t crc = ~0U;
    for (size_t i=8; i<n; i++) {
        crc ^= buf[i];
        for (int b=0; b<8; b++) crc = (crc>>1) ^ ((crc & 1) ? 0xedb88320U : 0);
    }
    if (~crc != word(buf+4)) {
        fprintf(stderr, "%s: expected %08x, calculated %08x\n", path, word(buf+4), ~crc);
        exit(1);
    }
    return n;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "validate")) {
        image(argv[2], candidate);
        return 0;
    }
    require(argc == 4 && (!strcmp(argv[1], "check") || !strcmp(argv[1], "install")),
            "eg-boot-volume check|install previous.eg01 next.eg01");
    image(argv[2], previous);
    int64_t size = image(argv[3], candidate);
    require(memcmp(previous, candidate, CAP) != 0, "identical bundles");
    healthy();
    require(load(VOLUME, live)==CAP && !memcmp(live, previous, CAP), "previous volume including padding");
    healthy();
    puts("Verified both bundles and full installed volume");
    if (!strcmp(argv[1], "check")) return 0;

    require(image(argv[3], previous) == (size_t)size && !memcmp(candidate, previous, CAP),
            "candidate changed");
    property("/sys/class/ubi/ubi0/ro_mode", "0\n");
    int fd = open(VOLUME, O_WRONLY);
    require(fd >= 0, VOLUME);
    require(ioctl(fd, UBI_IOCVOLUP, &size) == 0, "start UBI volume update");
    for (int64_t pos=0; pos<size;) {
        ssize_t n = write(fd, candidate+pos, size-pos);
        require(n > 0, "write");
        pos += n;
    }
    require(!close(fd), "close");
    sync();
    require(load(VOLUME, live)==CAP && !memcmp(candidate, live, CAP), "readback");
    healthy();
    puts("Verified updated volume including padding");
    return 0;
}
