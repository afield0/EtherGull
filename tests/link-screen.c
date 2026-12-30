// SPDX-License-Identifier: GPL-2.0-only
#include "../src/link.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static Surface lcd, previous, frame;
static size_t pixels;

static void paint(const Surface *src, int x, int y, int w, int h)
{
    assert(x >= 0 && y >= 0 && w > 0 && h > 0);
    assert(x+w <= WIDTH && y+h <= HEIGHT);
    for (int j = y; j < y+h; j++) {
        int offset = 2*(j*WIDTH+x);
        memcpy(lcd.data+offset, src->data+offset, 2*w);
    }
    pixels += w*h;
}

static void update(Links *links, enum Carrier a, enum Carrier b, int expected)
{
    Port ports[2] = {links->ports[0], links->ports[1]};
    ports[0].state = a;
    ports[1].state = b;
    links->active = select_port(links, ports);
    assert(links->active == expected);
    memcpy(links->ports, ports, sizeof(ports));
    draw_links(&frame, links);
    pixels = 0;
    present_changes(&previous, &frame, paint);
    assert(!memcmp(&frame, &previous, sizeof(frame)));
    assert(!memcmp(&frame, &lcd, sizeof(frame)));
}

int main(int argc, char **argv)
{
    assert(!strcmp(boot_source("rootfs ethergull_source=nand-sd quiet"), "DEV"));
    assert(!strcmp(boot_source("ethergull_source=nand\n"), "NAND"));
    assert(!strcmp(boot_source("ethergull_source=uboot-nand"), "NAND"));
    assert(!strcmp(boot_source("ethergull_source=fel"), "DEV"));
    assert(!strcmp(boot_source("ethergull_source=sdx"), "UNKNOWN"));
    assert(!strcmp(boot_source("xethergull_source=sd"), "UNKNOWN"));
    assert(!strcmp(boot_source("ethergull_source=sd ethergull_source=nand"), "UNKNOWN"));
    assert(!strcmp(boot_source("quiet -- ethergull_source=sd"), "UNKNOWN"));
    assert(!strcmp(boot_source("ethergull_source=uboot-sd"), "SD"));
    assert(!strcmp(boot_source("ethergull_source=uboot-ram"), "DEV"));
    assert(!strcmp(boot_source("ethergull_source=fel-sd"), "DEV"));
    assert(!strcmp(boot_route("ethergull_source=sd"), "SD / SD"));
    assert(!strcmp(boot_route("ethergull_source=nand-sd"), "NAND / SD"));
    assert(!strcmp(boot_route("ethergull_source=nand"), "NAND / NAND"));
    assert(!strcmp(boot_route("ethergull_source=fel"), "FEL / USB"));
    Links links = {.boot=boot_source("ethergull_source=sd")};
    assert(!strcmp(links.boot, "SD"));
    update(&links, MISSING, MISSING, 0);
    update(&links, DOWN, DOWN, 0);
    strcpy(links.ports[0].mac, "02:AB:CD:12:34:50");
    strcpy(links.ports[1].mac, "02:AB:CD:12:34:51");
    update(&links, DOWN, DOWN, 0);
    assert(pixels > 0);
    assert(33+text_width(links.ports[1].mac,2) <= WIDTH);
    links.ports[0].mbps = 1000;
    links.ports[0].full = ON;
    links.ports[0].autoneg = ON;
    update(&links, UP, DOWN, 0);
    assert(pixels > 0 && pixels < WIDTH*HEIGHT);
    if (argc == 2) {
        FILE *out = fopen(argv[1], "wb");
        assert(out && fwrite(frame.data, 1, FRAME_BYTES, out) == FRAME_BYTES);
        fclose(out);
    }
    update(&links, UP, DOWN, 0);
    assert(pixels == 0);
    // The last digit of the unplugged port must be visible and refresh independently.
    links.ports[1].mac[16] = 'F';
    update(&links, UP, DOWN, 0);
    assert(pixels > 0 && pixels < 1024);
    links.ports[0].rx_errors++;
    update(&links, UP, DOWN, 0);
    assert(pixels > 0 && pixels < 1024);
    printf("RX counter update: %zu bytes of %u\n", pixels*2, FRAME_BYTES);
    links.ports[1].full = OFF;
    links.ports[1].mbps = 100;
    update(&links, UP, UP, 1);
    update(&links, UP, UP, 1);
    assert(pixels == 0);
    update(&links, UP, DOWN, 0);
    update(&links, DOWN, UP, 1);
    Neighbor ad = {.protocol=LLDP, .name="edge-switch.example", .port="Gi1/0/17",
                   .address="192.0.2.10", .management=true, .vlan=78};
    for (int i=0; i<2; i++) {
        draw_neighbor(&frame, &links, &ad);
        present_changes(&previous, &frame, paint);
        assert(!memcmp(lcd.data, frame.data, FRAME_BYTES));
        if (argc == 2) {
            FILE *out = fopen(i ? "build/cdp.rgb" : "build/lldp.rgb", "wb");
            assert(out && fwrite(frame.data, 1, FRAME_BYTES, out) == FRAME_BYTES);
            fclose(out);
        }
        ad.protocol = CDP;
        strcpy(ad.port,"GigabitEthernet1/0/17");
        strcpy(ad.address,"2001:db8:ffff:ffff:ffff:ffff:ffff:ffff");
    }
    update(&links, DOWN, DOWN, 1);
    update(&links, DOWN, MISSING, 0);
    update(&links, DISABLED, DOWN, 1);
    update(&links, DISABLED, DISABLED, 1);
    update(&links, DOWN, DISABLED, 0);
    puts("Link transitions and partial redraws OK");
}
