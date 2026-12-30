// SPDX-License-Identifier: GPL-2.0-only
// Attach only the expected read-only system partition, on demand.
#include <fcntl.h>
#include <mtd/ubi-user.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

static int matches(const char *path, const char *expected)
{
    char buf[64] = {0};
    int fd = open(path, O_RDONLY);
    if (fd < 0) return 0;
    ssize_t n = read(fd, buf, sizeof(buf)-1);
    close(fd);
    return n > 0 && !strcmp(buf, expected);
}

int main(void)
{
    if (!matches("/sys/class/mtd/mtd4/name", "sys\n") ||
        !matches("/sys/class/mtd/mtd4/offset", "7471104\n") ||
        !matches("/sys/class/mtd/mtd4/size", "260964352\n") ||
        !matches("/sys/class/mtd/mtd4/erasesize", "131072\n") ||
        !matches("/sys/class/mtd/mtd4/writesize", "2048\n")) {
        fputs("Unexpected NAND layout\n", stderr);
        return 1;
    }
    int fd = open("/dev/ubi_ctrl", O_RDWR);
    struct ubi_attach_req req = { .ubi_num = 0, .mtd_num = 4, .vid_hdr_offset = 2048 };
    if (fd < 0 || ioctl(fd, UBI_IOCATT, &req) < 0) {
        perror("attach sys");
        return 1;
    }
    close(fd);
    return !matches("/sys/class/ubi/ubi0_4/name", "boot\n");
}
