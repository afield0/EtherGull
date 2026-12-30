// SPDX-License-Identifier: GPL-2.0-only
// Render documentation fixtures through the firmware's RGB565 drawing code.
#include "../src/diagnostics.h"
#include <stdio.h>
#include <stdlib.h>

static Surface frame;

static void save(const char *name)
{
    FILE *file = fopen(name, "wb");
    if (!file || fwrite(frame.data, 1, FRAME_BYTES, file) != FRAME_BYTES || fclose(file)) {
        perror(name);
        exit(EXIT_FAILURE);
    }
}

int main(void)
{
    Links links = {
        .active = 1, .boot = boot_source("ethergull_source=sd"),
        .ports = {{.state=DOWN, .mac="02:AB:CD:12:34:50"},
                  {.state=UP, .mac="02:AB:CD:12:34:51", .mbps=1000, .full=ON, .autoneg=ON}}
    };
    Neighbor lldp = {.protocol=LLDP, .name="access-03", .port="Gi1/0/17",
                     .address="192.0.2.10", .management=true, .vlan=78, .ttl=120};
    Neighbor cdp = {.protocol=CDP, .name="access-03.example", .port="Gi1/0/17",
                    .address="2001:db8:78::10", .management=true, .vlan=78, .ttl=180};
    Listener listener = {0};
    remember(&listener.cache, &lldp, 0);
    remember(&listener.cache, &cdp, 0);
    Diagnostics diag = {
        .mode="active", .leased=true, .ip="192.0.2.42", .mask="255.255.255.0",
        .gateway="192.0.2.1", .dns={"192.0.2.2","192.0.2.3"}, .lease=3600,
        .ping_loss={"0","0"}, .ping_avg={"8.4","12.6"}, .web="PASS", .ncsi="NONE",
        .speed="1000", .vlan="78", .router="192.0.2.1"
    };
    draw_links(&frame, &links);
    // The live LCD loop overlays the current mode on the link page.
    text_at(&frame,10,48,2,0x455f,"ACTIVE");
    save("link.rgb");
    draw_neighbor(&frame, &links, &lldp);
    save("lldp.rgb");
    draw_neighbor(&frame, &links, &cdp);
    save("cdp.rgb");
    draw_diag(&frame, &links, &diag, &listener, ADDRESS, 10);
    save("address.rgb");
    draw_diag(&frame, &links, &diag, &listener, INTERNET, 10);
    save("internet.rgb");
    draw_diag(&frame, &links, &diag, &listener, POLICY, 10);
    save("profile.rgb");
    links.ports[1].phy=(Phy){.valid=1,.status=0x3800};
    draw_diag(&frame, &links, &diag, &listener, HEALTH, 124);
    save("health.rgb");
    return 0;
}
