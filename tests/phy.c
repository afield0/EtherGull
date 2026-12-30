// SPDX-License-Identifier: GPL-2.0-only
#include "../src/phy.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>

static unsigned reg[32] = {
    [MII_PHYSID1]=0x7b74, [MII_PHYSID2]=0x4412,
    [MII_BMCR]=BMCR_ANENABLE, [MII_BMSR]=BMSR_ANEGCOMPLETE|BMSR_LSTATUS,
    [MII_STAT1000]=0x3800
};
static int status_reads;

int __wrap_ioctl(int fd, unsigned long request, ...)
{
    assert(fd==7);
    va_list args;
    va_start(args,request);
    struct ifreq *req=va_arg(args,struct ifreq *);
    va_end(args);
    struct mii_ioctl_data data;
    memcpy(&data,&req->ifr_ifru,sizeof(data));
    assert(!strcmp(req->ifr_name,"eth1"));
    if (request==SIOCGMIIPHY) data.phy_id=2;
    else assert(request==SIOCGMIIREG && data.phy_id==2);
    assert(data.reg_num<32);
    if (data.reg_num==MII_STAT1000) status_reads++;
    data.val_out=reg[data.reg_num];
    memcpy(&req->ifr_ifru,&data,sizeof(data));
    return 0;
}

int main(void)
{
    Phy p;
    assert(!read_phy(7,"eth1",1000,&p) && p.valid && p.status==0x3800 && p.address==2);
    reg[MII_STAT1000]=0x18ff;
    assert(!read_phy(7,"eth1",1000,&p) && p.valid && p.status==0x18ff);
    reg[MII_STAT1000]=0xffff;
    assert(!read_phy(7,"eth1",1000,&p) && !p.valid);
    assert(!read_phy(7,"eth1",100,&p) && !p.valid);
    reg[MII_CTRL1000]=1<<13;
    assert(!read_phy(7,"eth1",1000,&p) && !p.valid && p.test==1);
    reg[MII_CTRL1000]=0;
    reg[MII_BMSR]=BMSR_LSTATUS;
    assert(!read_phy(7,"eth1",1000,&p) && !p.valid);
    reg[MII_PHYSID2]=0xffff;
    assert(read_phy(7,"eth1",1000,&p)==1 && !p.valid);
    assert(status_reads==3);
    puts("Read-only MAE0621A samples and unavailable status passed");
}
