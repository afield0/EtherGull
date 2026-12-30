// SPDX-License-Identifier: GPL-2.0-only
#include "link.h"
#include <stdio.h>
#include <ctype.h>
#include <string.h>

enum { NAVY=0x0863, PANEL=0x1105, RULE=0x2229, ICE=0xefbf, MUTED=0x95b9,
       MINT=0x47d6, AMBER=0xfe28, CYAN=0x455f };

static void center(Surface *s, int x, int y, int scale, uint16_t color, const char *str)
{
    text_at(s, x-text_width(str,scale)/2, y, scale, color, str);
}

static void errors(Surface *s, int center_x, int64_t count)
{
    char buf[16] = "--";
    if (count > 999999999) snprintf(buf, sizeof(buf), "999999999+");
    else if (count >= 0) snprintf(buf, sizeof(buf), "%lld", (long long)count);
    center(s, center_x, 288, count > 999999999 ? 1 : count > 999999 ? 2 : 3, count > 0 ? AMBER : ICE, buf);
}

// The card can provide a profile even when the kernel came from NAND.
static const char *boot_path(const char *cmdline, int compact)
{
    static const struct { const char *tag, *route, *label; } paths[] = {
        {"sd", "SD / SD", "SD"}, {"nand-sd", "NAND / SD", "DEV"},
        {"nand", "NAND / NAND", "NAND"}, {"uboot-nand", "U-BOOT / NAND", "NAND"},
        {"uboot-sd", "U-BOOT / SD", "SD"}, {"sdtest", "U-BOOT / SD", "SD"},
        {"uboot-ram", "U-BOOT / RAM", "DEV"}, {"fel", "FEL / USB", "DEV"},
        {"fel-sd", "FEL / SD", "DEV"}
    };
    const char *prefix = "ethergull_source=";
    const char *label = NULL;
    while (*cmdline) {
        cmdline += strspn(cmdline, " \t\r\n");
        size_t n = strcspn(cmdline, " \t\r\n");
        if (n == 2 && !strncmp(cmdline, "--", 2)) break;
        if (!strncmp(cmdline, prefix, strlen(prefix))) {
            if (label) return "UNKNOWN";
            label = "UNKNOWN";
            const char *value = cmdline + strlen(prefix);
            for (size_t i=0; i<sizeof(paths)/sizeof(paths[0]); ++i)
                if (n == strlen(prefix)+strlen(paths[i].tag) &&
                    !strncmp(value, paths[i].tag, strlen(paths[i].tag)))
                    label = compact ? paths[i].label : paths[i].route;
        }
        cmdline += n;
    }
    return label ? label : "UNKNOWN";
}

const char *boot_source(const char *cmdline) { return boot_path(cmdline, 1); }
const char *boot_route(const char *cmdline) { return boot_path(cmdline, 0); }

static void header(Surface *s, const Links *links)
{
    rect(s, 0, 0, WIDTH, HEIGHT, NAVY);
    rect(s, 0, 0, WIDTH, 42, PANEL);
    const char *boot = links->boot ? links->boot : "UNKNOWN";
    text_at(s, 10, 29, 1, MUTED, EG_VERSION);
    text_at(s, WIDTH-10-text_width(boot,1), 29, 1, CYAN, boot);
    // A gull in flight.
    for (int i = 0; i < 12; ++i) {
        int rise = (i*i)/14;
        rect(s, 10+i, 6+rise, 3, 3, CYAN);
        rect(s, 34-i, 6+rise, 3, 3, CYAN);
    }
    text_at(s, 44, 5, 2, ICE, "ETHERGULL");
    for (int i = 0; i < 2; ++i) {
        int x = 157 + 42*i;
        enum Carrier state = links->ports[i].state;
        uint16_t c = state == UP ? MINT : state == DOWN ? AMBER : MUTED;
        rect(s, x, 9, 6, 6, c);
        text_at(s, x+9, 9, 1, links->active == i ? ICE : MUTED, state == DISABLED ? "OFF" : i ? "ETH1" : "ETH0");
        if (links->active == i) rect(s, x-3, 22, 38, 2, c);
    }
}

void draw_links(Surface *s, const Links *links)
{
    header(s, links);
    const Port *p = &links->ports[links->active];
    if (p->state == UP) {
        center(s, 120, 70, 2, MINT, "LINK UP");
        if (p->mbps && p->mbps <= 1000) {
            char buf[8];
            snprintf(buf, sizeof(buf), "%u", p->mbps);
            int width = text_width(buf, 7);
            int x = (WIDTH-width-12-text_width("Mbps", 2))/2;
            text_at(s, x, 92, 7, ICE, buf);
            text_at(s, x+width+12, 127, 2, MINT, "Mbps");
        } else center(s, 120, 110, 2, ICE, "SPEED UNKNOWN");
    } else if (p->state == DISABLED) {
        center(s, 120, 79, 4, MUTED, "PORTS OFF");
        center(s, 120, 118, 2, ICE, "CHECK CONFIG");
    } else {
        int down = p->state == DOWN;
        center(s, 120, 79, 4, down ? AMBER : MUTED, down ? "NO LINK" : "WAITING");
        center(s, 120, 118, 2, ICE, down ? "CONNECT ETHERNET" : "CHECKING PORTS");
    }
    const char *duplex = p->full == ON ? "FULL DUPLEX" : p->full == OFF ? "HALF DUPLEX" : "DUPLEX --";
    const char *autoneg = p->autoneg == ON ? "AUTO NEG ON" : p->autoneg == OFF ? "AUTO NEG OFF" : "AUTO NEG --";
    center(s, 120, 151, 2, p->full == OFF ? AMBER : ICE, duplex);
    center(s, 120, 172, 2, ICE, autoneg);
    rect(s, 10, 194, WIDTH-20, 1, RULE);
    for (int i = 0; i < 2; ++i) {
        const char *mac = links->ports[i].mac;
        int y = 204 + 24*i;
        text_at(s, 5, y+4, 1, i == links->active ? CYAN : MUTED, i ? "ETH1" : "ETH0");
        text_at(s, 33, y, 2, i == links->active ? ICE : MUTED, *mac ? mac : "--");
    }
    rect(s, 0, 252, WIDTH, 68, PANEL);
    rect(s, 119, 261, 1, 48, RULE);
    center(s, 60, 262, 2, MUTED, "RX ERRORS");
    center(s, 180, 262, 2, MUTED, "TX ERRORS");
    errors(s, 60, p->rx_errors);
    errors(s, 180, p->tx_errors);
}

// Limit long IDs to three rows. Keep the suffix, which often identifies the jack.
static void field(Surface *s, int y, const char *value)
{
    char buf[55] = {0};
    size_t size = strlen(value);
    if (size > 54) snprintf(buf, sizeof(buf), "%.25s...%.26s", value, value+size-26);
    else memcpy(buf, value, size);
    for (char *p=buf; *p; ++p) {
        int c = toupper((unsigned char)*p);
        *p = isalnum(c) || strchr(" .:/_-()+", c) ? c : '?';
    }
    for (int i=2; i>=0; --i) {
        if (buf[18*i]) text_at(s, 10, y+18*i, 2, ICE, buf+18*i);
        buf[18*i] = 0;
    }
}

void draw_neighbor(Surface *s, const Links *links, const Neighbor *ad)
{
    header(s, links);
    int lldp = ad->protocol == LLDP;
    text_at(s, 10, 48, 2, MINT, lldp ? "LLDP NEIGHBOR" : "CDP NEIGHBOR");
    field(s, 73, ad->name);
    rect(s, 10, 133, WIDTH-20, 1, RULE);
    text_at(s, 10, 143, 2, MUTED, "PORT");
    char vlan[24];
    const char *label = lldp ? "PVID" : "NATIVE VLAN";
    if (ad->vlan) snprintf(vlan, sizeof(vlan), "%s %u", label, ad->vlan);
    else snprintf(vlan, sizeof(vlan), "%s --", label);
    text_at(s, WIDTH-10-text_width(vlan,1), 147, 1, CYAN, vlan);
    field(s, 166, ad->port);
    rect(s, 0, 227, WIDTH, 93, PANEL);
    text_at(s, 10, 237, 2, MUTED, ad->management || !ad->address[0] ? "MANAGEMENT IP" : "ADVERTISED IP");
    field(s, 259, ad->address[0] ? ad->address : "--");
}

#include "diagnostics.h"
#include <stdlib.h>

static void spaced_row(Surface *s,int n,const char *key,const char *value,int height)
{
    int y=72+n*height;
    if (n%2==0) rect(s,0,y,WIDTH,height,PANEL);
    y+=(height-32)/2;
    text_at(s,10,y,2,MUTED,key);
    if (!*value) value="--";
    int scale=text_width(value,2)>WIDTH-20?1:2;
    int color=!strcmp(value,"FAIL") || !strcmp(value,"NO REPLY") ||
              !strcmp(value,"ERROR") || !strcmp(value,"NO-ANSWER") ||
              !strcmp(value,"POSSIBLE") || !strcmp(value,"CERT") || !strcmp(value,"CLOCK") || !strcmp(value,"TIMEOUT") ? AMBER :
              (!strcmp(value,"PASS") || !strcmp(value,"NONE")) ? MINT : ICE;
    text_at(s,WIDTH-10-text_width(value,scale),y+18+(scale==1?3:0),scale,color,value);
}

static void row(Surface *s,int n,const char *key,const char *value)
{
    spaced_row(s,n,key,value,41);
}

static const char *match(const char *wanted,const char *got)
{
    if (!strcmp(wanted,"-")) return "SKIP";
    if (!*got) return "WAIT";
    return strcmp(wanted,got) ? "FAIL":"PASS";
}

void draw_diag(Surface *s,const Links *links,const Diagnostics *d,const Listener *l,int page,int64_t now)
{
    static const char *titles[]={"IPV4 / DHCP","LOCAL TESTS","VLAN","LINK HEALTH","IPV6","OT HINTS","PROFILE","INTERNET","SYSTEM"};
    header(s,links);
    const char *mode=!strcmp(d->mode,"development")?"DEV":!strcmp(d->mode,"active")?"ACTIVE":
                     !strcmp(d->mode,"silent")?"SILENT":"WAIT";
    text_at(s,10,48,2,MINT,titles[page]);
    text_at(s,WIDTH-10-text_width(mode,2),48,2,CYAN,mode);
    const Neighbor *a=lookup(&l->cache,LLDP,now),*b=lookup(&l->cache,CDP,now);
    char x[64]="", y[16]="", z[16]="";
    if (a && a->vlan) snprintf(y,sizeof(y),"%u",a->vlan);
    if (b && b->vlan) snprintf(z,sizeof(z),"%u",b->vlan);
    switch(page) {
    case ADDRESS:
        row(s,0,d->leased?"BOUND":"ADDRESS",*d->ip?d->ip:"REQUESTING");
        row(s,1,"MASK",d->mask);
        row(s,2,"GATEWAY",d->gateway);
        row(s,3,"DNS 1",d->dns[0]);
        row(s,4,"DNS 2",d->dns[1]);
        if (d->leased) snprintf(x,sizeof(x),"%u:%02u:%02u",d->lease/3600,d->lease/60%60,d->lease%60);
        row(s,5,"LEASE",x);
        break;
    case INTERNET:
        for (int i=0;i<2;i++) {
            const char *result="WAIT";
            if (*d->web) {
                result="NO REPLY";
                if (strcmp(d->ping_avg[i],"--")) {
                    snprintf(x,sizeof(x),"%s MS",d->ping_avg[i]);
                    result=x;
                } else if (!strcmp(d->ping_loss[i],"--")) result="ERROR";
            }
            row(s,i*2,i?"GOOGLE":"CLOUDFLARE",result);
            snprintf(x,sizeof(x),"%s PCT LOSS",d->ping_loss[i]);
            row(s,i*2+1,i?"8.8.8.8":"1.1.1.1",*d->web?x:"--");
        }
        row(s,4,"MS HTTPS",*d->web?d->web:"WAIT");
        row(s,5,"CAPTIVE PORTAL",*d->ncsi?d->ncsi:"WAIT");
        break;
    case CHECKS:
        row(s,0,"DHCP SERVER",d->leased?d->server:"");
        row(s,1,"GATEWAY",d->gateway);
        row(s,2,"ECHO",!d->probes?"OFF":!*d->loss?"WAIT":!strcmp(d->loss,"100")?"NO REPLY":
             !strcmp(d->loss,"--")?"UNKNOWN":"REPLY");
        if (*d->avg && strcmp(d->avg,"--")) snprintf(x,sizeof(x),"%s MS",d->avg);
        row(s,3,"MEAN RTT",x);
        row(s,4,"LOSS PCT",d->loss);
        row(s,5,"DNS PTR",d->probes?d->answer:"OFF");
        break;
    case VLAN:
        row(s,0,"LLDP PVID",y);
        row(s,1,"CDP NATIVE",z);
        for (int j=0;j<4;j++) {
            x[0]=0;
            if (l->seen[j]>now) snprintf(x,sizeof(x),"%u",l->tags[j]);
            row(s,j+2,j?"":"TAGS 120S",x);
        }
        break;
    case HEALTH: {
        const Port *p=&links->ports[links->active];
        const Phy *phy=&p->phy;
        unsigned idle=phy->status & 255;
        const char *unknown=p->mbps && p->mbps<1000?"N/A":"--";
        const char *rx[]={"CHECK","OK"};
        const char *labels[]={"LOCAL RX","REMOTE RX","IDLE ERR","CRC ERR","DROPS","UP TIME"};
        char crc[24]="--",drops[24],uptime[24];
        if (p->crc_errors>=0) snprintf(crc,sizeof(crc),"%lld",(long long)p->crc_errors);
        snprintf(drops,sizeof(drops),"%lld",p->carrier_drops>=0?(long long)p->carrier_drops:(long long)d->drops);
        snprintf(uptime,sizeof(uptime),"%lld S",(long long)(now-d->since));
        snprintf(x,sizeof(x),"%u%s",idle,idle==255?"+":"");
        const char *values[]={
            phy->valid?rx[!!(phy->status & LPA_1000LOCALRXOK)]:unknown,
            phy->valid?rx[!!(phy->status & LPA_1000REMRXOK)]:unknown,
            phy->valid?x:unknown,crc,drops,uptime
        };
        bool warn[]={phy->valid && !(phy->status & LPA_1000LOCALRXOK),
                     phy->valid && !(phy->status & LPA_1000REMRXOK),
                     phy->valid && idle,p->crc_errors>0,strcmp(drops,"0")!=0,false};
        for (int i=0;i<6;i++) {
            int top=72+i*41;
            if (!(i%2)) rect(s,0,top,WIDTH,41,PANEL);
            int scale=text_width(values[i],2)>105?1:2;
            text_at(s,10,top+13,2,MUTED,labels[i]);
            int color=warn[i]?AMBER:i<2 && phy->valid?MINT:ICE;
            text_at(s,WIDTH-10-text_width(values[i],scale),top+(scale==2?13:17),scale,color,values[i]);
        }
        break;
    }
    case SYSTEM: {
        int height=d->temperatures?41:62;
        snprintf(x,sizeof(x),"%lld S",(long long)(now-d->since));
        spaced_row(s,0,"STABLE",x,height);
        snprintf(x,sizeof(x),"%u",d->drops);
        spaced_row(s,1,"DROPS",x,height);
        snprintf(x,sizeof(x),"%.2f",d->rate);
        spaced_row(s,2,"ERRORS/S",d->rx<0||d->tx<0?"":x,height);
        spaced_row(s,3,"CONFIG",d->source,height);
        if (d->temperatures) {
            snprintf(x,sizeof(x),"%.1f C",d->cpu_mc/1000.0);
            row(s,4,"CPU TEMP",x);
            snprintf(x,sizeof(x),"%.1f C",d->ddr_mc/1000.0);
            row(s,5,"DDR TEMP",x);
        }
        break;
    }
    case IPV6:
        text_at(s,10,76,2,MUTED,l->ra_until>now?"RA PREFIX":"RA NOT SEEN");
        field(s,96,l->ra_until>now && *l->prefix?l->prefix:"--");
        text_at(s,10,155,2,MUTED,"SLAAC");
        field(s,175,*d->global?d->global:"--");
        text_at(s,10,234,2,MUTED,"DHCPV6");
        field(s,254,*d->dhcp6?d->dhcp6:d->v6 && d->selected?"WAIT":"OFF");
        break;
    case INDUSTRIAL: {
        const char *names[]={"PROFINET","ETHERCAT","GOOSE","TCP 502","ENIP PORTS"};
        for(int j=0;j<5;j++) row(s,j,names[j],l->ot[j]>now?"SEEN":"");
        snprintf(x,sizeof(x),"%u%s",l->sources,l->sources==16?"+":"");
        row(s,5,"SOURCES",x);
        break;
    }
    case POLICY:
        if (links->ports[links->active].mbps) snprintf(x,sizeof(x),"%u",links->ports[links->active].mbps);
        row(s,0,"SPEED",match(d->speed,x)); row(s,1,"EXPECT MBPS",d->speed);
        row(s,2,"VLAN",*y && *z && strcmp(y,z) && strcmp(d->vlan,"-")?"FAIL":match(d->vlan,*y?y:z));
        row(s,3,"EXPECT VLAN",d->vlan);
        row(s,4,"GATEWAY",match(d->router,d->gateway)); row(s,5,"EXPECT",d->router);
        break;
    }
}
