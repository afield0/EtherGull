// SPDX-License-Identifier: GPL-2.0-only
#include "pattern.h"
#include "diagnostics.h"
#include <linux/rtnetlink.h>
#include <poll.h>
#include <sys/socket.h>
#include <errno.h>
#include <fcntl.h>
#include <gpiod.h>
#include <linux/spi/spidev.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#define DEVICE "/dev/spidev1.0"
#define CHIP "3604000.pinctrl"
enum { DC, RESET, BL, LINES };
static const char *const names[] = {"DC PG14", "RST PG15", "BL PD16"};
static const unsigned offsets[] = {6*32+14, 6*32+15, 3*32+16};
static struct gpiod_chip *chip;
static struct gpiod_line_bulk lines;
static int values[LINES] = {1, 1, 0};
static int claimed, spi = -1;
static volatile sig_atomic_t stop;
static Surface frame, next;
static uint32_t speed = 1000000;

static void interrupted(int sig) { (void)sig; stop = 1; }

static void cleanup(void)
{
    if (claimed) {
        int idle[] = {1, 1, 0};
        gpiod_line_set_value_bulk(&lines, idle);
        gpiod_line_release_bulk(&lines);
    }
    if (chip) gpiod_chip_close(chip);
    if (spi >= 0) close(spi);
}

static void fail(const char *msg)
{
    perror(msg);
    exit(EXIT_FAILURE);
}

static void delay_ms(unsigned ms)
{
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
    while (nanosleep(&t, &t) < 0 && errno == EINTR && !stop) {}
    if (stop) exit(0);
}

static void gpio(int drive)
{
    chip = gpiod_chip_open_by_label(CHIP);
    if (!chip) fail(CHIP);
    gpiod_line_bulk_init(&lines);
    int busy = 0;
    for (int i = 0; i < LINES; ++i) {
        struct gpiod_line *line = gpiod_chip_get_line(chip, offsets[i]);
        if (!line) fail(names[i]);
        const char *consumer = gpiod_line_consumer(line);
        int used = gpiod_line_is_used(line);
        printf("%s offset %u %s\n", names[i], offsets[i],
               used ? (consumer ? consumer : "busy") : "unclaimed");
        busy |= used;
        gpiod_line_bulk_add(&lines, line);
    }
    if (busy) { fputs("GPIO already in use\n", stderr); exit(1); }
    if (drive) {
        if (gpiod_line_request_bulk_output(&lines, "ethergull-lcd", values))
            fail("claim LCD lines");
        claimed = 1;
    }
}

static void set_line(int i, int value)
{
    if (stop) exit(0);
    values[i] = value;
    if (gpiod_line_set_value_bulk(&lines, values)) fail(names[i]);
}

static void open_spi(int configure)
{
    spi = open(DEVICE, configure ? O_RDWR : O_RDONLY);
    if (spi < 0) fail(DEVICE);
    uint8_t mode = SPI_MODE_0, bits = 8;
    if (configure && (ioctl(spi, SPI_IOC_WR_MODE, &mode) ||
                      ioctl(spi, SPI_IOC_WR_BITS_PER_WORD, &bits)))
        fail("SPI setup");
    if (ioctl(spi, SPI_IOC_RD_MODE, &mode) ||
        ioctl(spi, SPI_IOC_RD_BITS_PER_WORD, &bits)) fail("SPI settings");
    printf("%s mode %u, %u bits\n", DEVICE, mode, bits);
    if (configure && (mode != SPI_MODE_0 || bits != 8)) exit(1);
}

static void transfer(const uint8_t *tx, uint8_t *rx, size_t size)
{
    if (stop) exit(0);
    struct spi_ioc_transfer t = {
        .tx_buf = (uintptr_t)tx, .rx_buf = (uintptr_t)rx,
        .len = size, .speed_hz = speed, .bits_per_word = 8,
    };
    int n = ioctl(spi, SPI_IOC_MESSAGE(1), &t);
    if (n < 0) fail("SPI transfer");
    if ((size_t)n != size) { fputs("Short SPI transfer\n", stderr); exit(1); }
}

static int loopback(void)
{
    uint8_t tx[256], rx[256] = {0};
    speed = 1000000;
    open_spi(1);
    for (unsigned i = 0; i < sizeof(tx); ++i) tx[i] = (i * 73 + 85) & 255;
    transfer(tx, rx, sizeof(tx));
    for (unsigned i = 0; i < sizeof(tx); ++i)
        if (tx[i] != rx[i]) {
            fprintf(stderr, "Byte %u sent %02x received %02x\n", i, tx[i], rx[i]);
            return 1;
        }
    puts("SPI1 loopback passed at 1 MHz, 256 bytes");
    return 0;
}

static void command(uint8_t op, const uint8_t *data, size_t size)
{
    set_line(DC, 0);
    transfer(&op, NULL, 1);
    set_line(DC, 1);
    if (size) transfer(data, NULL, size);
}

static void init_panel(uint8_t orientation)
{
    open_spi(1);
    gpio(1);
    set_line(RESET, 0);
    delay_ms(20);
    set_line(RESET, 1);
    delay_ms(150);
    command(0x11, NULL, 0); // Sleep out
    delay_ms(120);
    command(0x36, &orientation, 1);
    command(0x3a, (uint8_t[]){0x55}, 1); // RGB565
    command(0x21, NULL, 0); // IPS inversion
    command(0x13, NULL, 0); // Normal display
}

static void send_region(const Surface *s, int x, int y, int w, int h)
{
    // Keep the tested landscape panel settings. The old left edge is now
    // the top, so the panel scans each portrait column from top to bottom.
    unsigned left = y, right = y+h-1, top = WIDTH-x-w, bottom = WIDTH-x-1;
    command(0x2a, (uint8_t[]){left >> 8, left, right >> 8, right}, 4);
    command(0x2b, (uint8_t[]){top >> 8, top, bottom >> 8, bottom}, 4);
    command(0x2c, NULL, 0);
    uint8_t buf[3840];
    size_t n = 0;
    for (int col = x+w-1; col >= x; --col) {
        for (int row = y; row < y+h; ++row) {
            const uint8_t *pixel = s->data + 2*(row*WIDTH+col);
            buf[n++] = pixel[0];
            buf[n++] = pixel[1];
            if (n == sizeof(buf)) {
                transfer(buf, NULL, n);
                n = 0;
            }
        }
    }
    if (n) transfer(buf, NULL, n);
}

static void show_first(uint8_t orientation)
{
    send_region(&frame, 0, 0, WIDTH, HEIGHT);
    command(0x29, NULL, 0);
    delay_ms(20);
    set_line(BL, 1);
    printf("%dx%d RGB565, requested %u Hz, MADCTL %02x. Ctrl-C to stop.\n",
           WIDTH, HEIGHT, speed, orientation);
}

static void boot_marker(const char *event)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return;
    int fd = open("/dev/console", O_WRONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return;
    dprintf(fd, "EtherGull %s at %lld.%03lds\n", event, (long long)ts.tv_sec,
            ts.tv_nsec / 1000000L);
    close(fd);
}

static void live(void)
{
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0) fail("ethtool socket");
    int events = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC | SOCK_NONBLOCK, NETLINK_ROUTE);
    struct sockaddr_nl addr = {.nl_family = AF_NETLINK, .nl_groups = RTMGRP_LINK};
    if (events >= 0 && bind(events, (struct sockaddr *)&addr, sizeof(addr))) {
        close(events);
        events = -1;
    }
    struct pollfd watch = {.fd = events, .events = POLLIN};
    char command_line[4096] = "";
    FILE *cmdline = fopen("/proc/cmdline", "r");
    if (cmdline) {
        if (!fgets(command_line, sizeof(command_line), cmdline)) command_line[0] = 0;
        fclose(cmdline);
    }
    Links links = {.boot = boot_source(command_line)};
    printf("EtherGull %s bootloader / kernel: %s\n", EG_VERSION, boot_route(command_line));
    Diagnostics diag[2] = {0};
    Listener listeners[2] = {0};
    int64_t page_start = 0;
    int last_page = 0, last_drawn = -99;
    int inherited = 0;
#ifdef EG_BOOT_SPLASH
    // Only the SD lab loader sets this after a completed frame and E907 reset.
    const char *flag = strstr(command_line, " ethergull_splash=1 ");
    if (flag && (!strcmp(boot_route(command_line), "SD / SD") ||
                 !strcmp(boot_route(command_line), "NAND / NAND"))) {
        open_spi(1);
        values[BL] = 1;
        gpio(1);
        inherited = 1;
        boot_marker("splash takeover");
    } else
#endif
    init_panel(0x70);
    int initial = 1, first_carrier = 1;
    while (!stop) {
        Links old = links;
        read_links(&links, fd);
        Port *p = &links.ports[links.active];
        if (first_carrier && p->state == UP) {
            boot_marker("carrier");
            first_carrier = 0;
        }
        if (initial || old.active != links.active ||
            old.ports[0].state != links.ports[0].state ||
            old.ports[1].state != links.ports[1].state ||
            old.ports[links.active].mbps != p->mbps) {
            printf("eth%d %s %u Mbps\n", links.active,
                   p->state == UP ? "link up" : p->state == DOWN ? "no link" : p->state == DISABLED ? "disabled" : "unavailable", p->mbps);
            fflush(stdout);
        }
        struct timespec ts;
        if (clock_gettime(CLOCK_MONOTONIC, &ts)) fail("monotonic clock");
        int64_t now = ts.tv_sec;
        for (int i=0; i<2; ++i)
            update_listener(&listeners[i], i, links.ports[i].state == UP, now);
        if (old.active != links.active || old.ports[links.active].state != p->state) {
            page_start = now;
            last_page = 0;
        }
        Listener *l=&listeners[links.active];
        Diagnostics *d=&diag[links.active];
        for (int i=0;i<2;i++) {
            Links view=links;
            view.active=i;
            read_diag(&diag[i],&view,now);
        }
        int pages[3+DIAG_COUNT]={-1}, count=1;
        if (p->state==UP) {
            if (d->selected) pages[count++]=ADDRESS;
            for (int i=0;i<PROTOCOLS;i++)
                if (lookup(&l->cache,i,now)) pages[count++]=-2-i;
            if (d->internet) pages[count++]=INTERNET;
            if (d->selected) pages[count++]=CHECKS;
            if (strcmp(d->speed,"-") || strcmp(d->vlan,"-") || strcmp(d->router,"-"))
                pages[count++]=POLICY;
            pages[count++]=VLAN;
            if ((d->v6 && d->selected) || l->ra_until>now || *d->global) pages[count++]=IPV6;
            if (l->sources) pages[count++]=INDUSTRIAL;
            pages[count++]=HEALTH;
        }
        if (last_page>=count) last_page=0;
        if (now-page_start>=5 && count>1) {
            last_page=(last_page+1)%count;
            page_start=now;
        }
        int page=pages[last_page];
        if (page>=0) draw_diag(&next,&links,d,l,page,now);
        else if (page<-1) draw_neighbor(&next,&links,lookup(&l->cache,-2-page,now));
        else {
            draw_links(&next,&links);
            const char *badge=!strcmp(d->mode,"active")?"ACTIVE":
                !strcmp(d->mode,"development")?"DEV":!strcmp(d->mode,"silent")?"SILENT":"WAIT";
            text_at(&next,10,48,2,0x455f,badge);
            if (!strcmp(d->source,"INVALID")) text_at(&next,160,48,2,0xfe28,"SD ERR");
        }
        if (initial || (page!=last_drawn && !strcmp(d->mode,"development"))) {
            printf("eth%d mode=%s page=%d ip=%s server=%s lease=%u loss=%s dns=%s slaac=%d dhcp6=%d ra=%d ncsi=%s web=%s\n",
                   links.active,d->mode,page,d->ip,d->server,d->lease,d->loss,d->answer,!!*d->global,!!*d->dhcp6,l->ra_until>now,d->ncsi,d->web);
            fflush(stdout);
            last_drawn=page;
        }
        if (initial) {
            frame = next;
            if (inherited) send_region(&frame, 0, 0, WIDTH, HEIGHT);
            else show_first(0x70);
            boot_marker("backlight");
            initial = 0;
        } else {
            present_changes(&frame, &next, send_region);
        }
        // Link notifications wake immediately. Poll statistics once a second
        // even if netlink is absent or a notification is lost.
        int ready = poll(&watch, 1, 1000);
        if (ready < 0 && errno != EINTR) fail("link poll");
        if (ready > 0) {
            char buf[4096];
            while (recv(events, buf, sizeof(buf), MSG_DONTWAIT) > 0) {}
        }
    }
    for (int i=0; i<2; ++i) close_listener(&listeners[i]);
    close(fd);
    if (events >= 0) close(events);
}

int main(int argc, char **argv)
{
    atexit(cleanup);
    signal(SIGINT, interrupted);
    signal(SIGTERM, interrupted);
    signal(SIGHUP, interrupted);
    if (argc == 2 && !strcmp(argv[1], "link")) {
        live();
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "raw")) {
        draw_pattern(frame.data);
        return fwrite(frame.data, 1, sizeof(frame), stdout) != sizeof(frame) || fflush(stdout);
    }
    if (argc == 2 && !strcmp(argv[1], "check")) {
        gpio(0);
        open_spi(0);
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "loopback")) return loopback();
    if (argc == 2 && !strcmp(argv[1], "pins")) {
        gpio(1);
        for (int i = 0; i < LINES; ++i) {
            for (int level = 0; level <= 1; ++level) {
                printf("%s = %d for 5 seconds\n", names[i], level);
                set_line(i, level);
                delay_ms(5000);
            }
            set_line(i, i == BL ? 0 : 1);
        }
        return 0;
    }
    if (argc >= 2 && !strcmp(argv[1], "bars")) {
        uint8_t orientation = 0x70;
        for (int i = 2; i < argc; ++i) {
            if (!strcmp(argv[i], "flip")) orientation = (orientation & 8) | 0xb0;
            else if (!strcmp(argv[i], "bgr")) orientation |= 8;
            else if (!strcmp(argv[i], "slow")) speed = 1000000;
            else goto usage;
        }
        draw_pattern(frame.data);
        init_panel(orientation);
        show_first(orientation);
        while (!stop) delay_ms(250);
        return 0;
    }
usage:
    fputs("Usage: eg-lcd link | check | pins | loopback | bars [flip] [bgr] [slow] | raw\n", stderr);
    return 2;
}
