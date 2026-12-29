// SPDX-License-Identifier: GPL-2.0-only
// Exercise the real ARM code against simulated SPI and GPIO endpoints.
#include <assert.h>
#include <signal.h>
#include <stdlib.h>
#include <stdarg.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <linux/spi/spidev.h>
#include <gpiod.h>
#include <time.h>
#include "../src/pattern.h"

static int pins[3], op, index_in_sequence, requested, released;
static uint8_t received[FRAME_BYTES];
static size_t written;
static const uint8_t commands[] = {0x11,0x36,0x3a,0x21,0x13,0x2a,0x2b,0x2c,0x29};

struct gpiod_chip *gpiod_chip_open_by_label(const char *label)
{
    assert(!strcmp(label, "3604000.pinctrl"));
    return (struct gpiod_chip *)&requested;
}

struct gpiod_line *gpiod_chip_get_line(struct gpiod_chip *chip, unsigned offset)
{
    static const unsigned expected[] = {206,207,112};
    static int n;
    assert(chip && n < 3 && offset == expected[n]);
    return (struct gpiod_line *)&pins[n++];
}

bool gpiod_line_is_used(struct gpiod_line *line) { assert(line); return false; }
const char *gpiod_line_consumer(struct gpiod_line *line) { assert(line); return NULL; }
void gpiod_chip_close(struct gpiod_chip *chip) { assert(chip); }
void gpiod_line_release_bulk(struct gpiod_line_bulk *lines)
{
    assert(lines->num_lines == 3 && pins[2] == 0);
    released = 1;
}

int gpiod_line_request_bulk_output(struct gpiod_line_bulk *lines,
                                   const char *name, const int *values)
{
    assert(lines->num_lines == 3 && name && !values[2]);
    requested = 1;
    memcpy(pins, values, sizeof(pins));
    return 0;
}

int gpiod_line_set_value_bulk(struct gpiod_line_bulk *lines, const int *values)
{
    assert(lines->num_lines == 3 && requested);
    if (values[2]) {
        assert(written == FRAME_BYTES && op == 0x29);
        raise(SIGINT);
    }
    memcpy(pins, values, sizeof(pins));
    return 0;
}

int __wrap_open(const char *path, int flags, ...)
{
    assert(!strcmp(path, "/dev/spidev1.0"));
    (void)flags;
    return 42;
}

int __wrap_nanosleep(const struct timespec *req, struct timespec *rem)
{
    (void)req; (void)rem;
    return 0;
}

int __wrap_ioctl(int fd, int request, ...)
{
    assert(fd == 42);
    va_list args;
    va_start(args, request);
    void *ptr = va_arg(args, void *);
    va_end(args);
    if ((unsigned)request == SPI_IOC_WR_MODE || (unsigned)request == SPI_IOC_RD_MODE) {
        assert(*(uint8_t *)ptr == 0);
        return 0;
    }
    if ((unsigned)request == SPI_IOC_WR_BITS_PER_WORD || (unsigned)request == SPI_IOC_RD_BITS_PER_WORD) {
        assert(*(uint8_t *)ptr == 8);
        return 0;
    }
    assert((unsigned)request == SPI_IOC_MESSAGE(1));
    struct spi_ioc_transfer *t = ptr;
    const uint8_t *data = (void *)(uintptr_t)t->tx_buf;
    if (t->rx_buf) {
        assert(!requested && t->len == 256 && t->speed_hz == 1000000);
        memcpy((void *)(uintptr_t)t->rx_buf, data, t->len);
        return t->len;
    }
    assert(pins[1] && !pins[2] && t->speed_hz == 1000000);
    if (!pins[0]) {
        assert(t->len == 1 && index_in_sequence < (int)sizeof(commands));
        op = *data;
        assert(op == commands[index_in_sequence++]);
    } else if (op == 0x2c) {
        assert(t->len <= 4096 && written + t->len <= sizeof(received));
        memcpy(received + written, data, t->len);
        written += t->len;
    } else if (op == 0x2a || op == 0x2b) {
        assert(t->len == 4 && !data[0] && !data[1]);
        assert((data[2]*256 + data[3]) == (op == 0x2a ? 319 : 239));
    } else {
        assert(t->len == 1 && ((op == 0x36 && *data == 0x70) || (op == 0x3a && *data == 0x55)));
    }
    return t->len;
}

int lcd_main(int, char **);
static void verify(void)
{
    uint8_t expected[FRAME_BYTES];
    draw_pattern(expected);
    assert(released && index_in_sequence == (int)sizeof(commands));
    for (int y=0; y<HEIGHT; ++y)
        for (int x=0; x<WIDTH; ++x)
            assert(!memcmp(received + 2*((WIDTH-1-x)*HEIGHT+y),
                           expected + 2*(y*WIDTH+x), 2));
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "bars")) atexit(verify);
    return lcd_main(argc, argv);
}
