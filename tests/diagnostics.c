// SPDX-License-Identifier: GPL-2.0-only
#include "../src/diagnostics.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    Listener l={0};
    unsigned char p[102]={0};
    p[12]=0x88; p[13]=0xa8;
    p[15]=78; p[16]=0x81; p[19]=10; p[20]=0x88; p[21]=0x92;
    for (int i=0;i<=22;i++) observe(&l,p,i,1);
    assert(l.tags[0]==78 && l.tags[1]==10 && l.seen[1]==121);
    assert(l.ot[0]==121 && l.sources==1);
    p[12]=0x08; p[13]=0; p[14]=0x45; p[17]=40; p[20]=p[21]=0;
    p[23]=6; p[36]=1; p[37]=246;
    observe(&l,p,54,2);
    assert(l.ot[3]==122 && l.sources==1);
    memset(p,0,sizeof(p));
    p[12]=0x86; p[13]=0xdd; p[14]=0x60; p[19]=48; p[20]=58; p[21]=255;
    p[22]=0xfe; p[23]=0x80; p[54]=134; p[61]=60;
    p[70]=3; p[71]=4; p[72]=64; p[86]=0x20; p[87]=1; p[88]=0xd; p[89]=0xb8;
    for(int i=0;i<102;i++) observe(&l,p,i,3);
    assert(!l.ra_until);
    observe(&l,p,102,3);
    assert(l.ra_until==63 && !strcmp(l.prefix,"2001:db8::/64"));
    p[71]=0; observe(&l,p,102,4);
    assert(!l.prefix[0]);
    Links links={.ports={{.state=UP,.mbps=1000}}};
    Diagnostics d={0};
    read_diag(&d,&links,1);
    links.ports[0].rx_errors=5;
    read_diag(&d,&links,6);
    assert(d.rate==1);
    links.ports[0].state=DOWN;
    read_diag(&d,&links,7);
    assert(d.drops==1);
    static Surface s;
    for (int page=0;page<DIAG_COUNT;page++) draw_diag(&s,&links,&d,&l,page,8);
    static Surface original;
    draw_diag(&original,&links,&d,&l,SYSTEM,8);
    d.temperatures=true;
    d.cpu_mc=40500;
    d.ddr_mc=41700;
    draw_diag(&s,&links,&d,&l,SYSTEM,8);
    assert(memcmp(&s,&original,sizeof(s)));
    original=s;
    d.ddr_mc=50700;
    draw_diag(&s,&links,&d,&l,SYSTEM,8);
    assert(memcmp(&s,&original,sizeof(s)));
    // Hidden pages, dynamic neighbors and a port change during a dwell.
    d=(Diagnostics){.up=true,.selected=true,.speed="-",.vlan="-",.router="-"};
    l=(Listener){0};
    Rotation r={0};
    screen_times(&d,"");
    assert(rotate_page(&r,&d,&l,100,true)==LINK_PAGE);
    assert(rotate_page(&r,&d,&l,5099,false)==LINK_PAGE);
    assert(rotate_page(&r,&d,&l,5100,false)==HEALTH);
    screen_times(&d," link:0 health:2 ipv4:0 checks:0 vlan:4 system:0");
    assert(rotate_page(&r,&d,&l,7000,true)==HEALTH);
    assert(rotate_page(&r,&d,&l,9000,false)==VLAN);
    Neighbor n={.protocol=LLDP,.ttl=6};
    remember(&l.cache,&n,10);
    assert(rotate_page(&r,&d,&l,10000,false)==VLAN);
    assert(rotate_page(&r,&d,&l,13000,false)==HEALTH);
    assert(rotate_page(&r,&d,&l,15000,false)==LLDP_PAGE);
    assert(rotate_page(&r,&d,&l,16000,false)==VLAN);
    d.up=false;
    assert(rotate_page(&r,&d,&l,16100,true)==LINK_PAGE);
    d.up=true;
    screen_times(&d,"link:0 health:0 ipv4:0 checks:0 vlan:0 system:0");
    assert(rotate_page(&r,&d,&l,17000,true)==LINK_PAGE);
    links.ports[0]=(Port){.state=UP,.mbps=1000,.phy={.valid=1,.status=0x3800}};
    draw_diag(&original,&links,&d,&l,HEALTH,18);
    links.ports[0].phy.status=0x18ff;
    draw_diag(&s,&links,&d,&l,HEALTH,18);
    assert(memcmp(&s,&original,sizeof(s)));
    links.ports[0].phy.valid=0;
    draw_diag(&s,&links,&d,&l,HEALTH,18);
    assert(memcmp(&s,&original,sizeof(s)));
    puts("QinQ, OT hints, RA, counters and diagnostic screens OK");
}
