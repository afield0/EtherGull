// SPDX-License-Identifier: GPL-2.0-only
#include "diagnostics.h"
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static FILE *status(int port, const char *suffix)
{
    char name[64];
    snprintf(name,sizeof(name),"/run/eg-eth%d.%s",port,suffix);
    return fopen(name,"r");
}

static void addresses(Diagnostics *d, const char *dev)
{
    struct ifaddrs *list;
    if (!getifaddrs(&list)) {
        for (struct ifaddrs *a=list;a;a=a->ifa_next) {
            if (!a->ifa_addr || strcmp(dev,a->ifa_name)) continue;
            if (a->ifa_addr->sa_family==AF_INET && a->ifa_netmask) {
                inet_ntop(AF_INET,&((struct sockaddr_in *)a->ifa_addr)->sin_addr,d->ip,16);
                inet_ntop(AF_INET,&((struct sockaddr_in *)a->ifa_netmask)->sin_addr,d->mask,16);
            } else if (a->ifa_addr->sa_family==AF_INET6) {
                struct in6_addr *v=&((struct sockaddr_in6 *)a->ifa_addr)->sin6_addr;
                char addr[46];
                if (!IN6_IS_ADDR_LINKLOCAL(v) && inet_ntop(AF_INET6,v,addr,sizeof(addr)) &&
                    strcmp(addr,d->dhcp6)) strcpy(d->global,addr);
            }
        }
        freeifaddrs(list);
    }
    char line[256], name[32];
    FILE *f=fopen("/proc/net/route","r");
    if (f) {
        unsigned dst,gw;
        while (fgets(line,sizeof(line),f))
            if (sscanf(line,"%31s%x%x",name,&dst,&gw)==3 && !dst && gw && !strcmp(name,dev)) {
                inet_ntop(AF_INET,&gw,d->gateway,16);
                break;
            }
        fclose(f);
    }
    f=fopen("/etc/resolv.conf","r");
    if (f) {
        int n=0;
        struct in_addr v;
        while (n<2 && fgets(line,sizeof(line),f))
            if (sscanf(line,"nameserver %31s",name)==1 && inet_pton(AF_INET,name,&v)==1)
                inet_ntop(AF_INET,&v,d->dns[n++],16);
        fclose(f);
    }
}

static bool read_temperature(const char *path, int *value)
{
    FILE *f=fopen(path,"r");
    if (!f) return false;
    bool valid=fscanf(f,"%d",value)==1 && *value>=-40000 && *value<=150000;
    fclose(f);
    return valid;
}

void read_diag(Diagnostics *d,const Links *links,int64_t now)
{
    int i=links->active;
    const Port *p=&links->ports[i];
    bool up=p->state==UP;
    if (up!=d->up) {
        if (!up) d->drops++;
        d->since=now;
        d->up=up;
        d->sample=0;
        d->rate=0;
    }
    if (!d->sample || now-d->sample>=5) {
        if (d->sample && d->rx>=0 && d->tx>=0 && p->rx_errors>=d->rx && p->tx_errors>=d->tx)
            d->rate=(double)(p->rx_errors-d->rx+p->tx_errors-d->tx)/(now-d->sample);
        d->rx=p->rx_errors;
        d->tx=p->tx_errors;
        d->temperatures=read_temperature("/run/lume-hwmon/temp1_input",&d->cpu_mc) &&
                        read_temperature("/run/lume-hwmon/temp2_input",&d->ddr_mc);
        d->sample=now;
    }
    const char *dev=i?"eth1":"eth0";
    char a[8]="no", b[8]="no", selected[8]="", internet[8]="no";
    strcpy(d->mode,"waiting");
    strcpy(d->source,"BOOT");
    strcpy(d->speed,"-"); strcpy(d->vlan,"-"); strcpy(d->router,"-");
    FILE *f=fopen("/run/eg-profile","r");
    if (f) {
        if (fscanf(f,"%15s%7s%7s%7s%7s%15s%11s%7s",d->mode,a,b,d->speed,d->vlan,d->router,d->source,internet)<7)
            strcpy(d->mode,"waiting");
        fclose(f);
    }
    f=fopen("/run/eg-port","r");
    if (f) { if (fscanf(f,"%7s",selected)!=1) selected[0]=0; fclose(f); }
    if (i && !access("/run/egdev/ssh.pid",F_OK)) {
        strcpy(d->mode,"development");
        if (!selected[0]) { strcpy(selected,dev); strcpy(a,"yes"); }
    }
    d->selected=up && !strcmp(selected,dev);
    d->probes=!strcmp(a,"yes");
    d->v6=!strcmp(b,"yes");
    d->internet=d->selected && d->probes && !strcmp(internet,"yes") &&
                (!strcmp(d->mode,"development") || !strcmp(d->mode,"active"));
    d->ncsi[0]=d->web[0]=0;
    d->leased=false;
    d->ip[0]=d->mask[0]=d->gateway[0]=d->dns[0][0]=d->dns[1][0]=0;
    d->global[0]=d->dhcp6[0]=d->server[0]=d->loss[0]=d->avg[0]=d->answer[0]=0;
    d->lease=0;
    if (!d->selected) return;
    f=status(i,"v6");
    if (f) {
        char addr[46];
        struct in6_addr v;
        if (fscanf(f,"%45s",addr)==1 && inet_pton(AF_INET6,addr,&v)==1)
            inet_ntop(AF_INET6,&v,d->dhcp6,46);
        fclose(f);
    }
    addresses(d,dev);
    f=status(i,"lease");
    char ip[16];
    if (f) {
        d->leased=fscanf(f,"%15s%15s%u",ip,d->server,&d->lease)==3 && !strcmp(ip,d->ip);
        fclose(f);
    } else if (i && (f=fopen("/run/egdev/dhcp.log","r"))) {
        char line[256];
        while (fgets(line,sizeof(line),f))
            if (sscanf(line,"udhcpc: lease of %15s obtained from %15[0-9.], lease time %u",ip,d->server,&d->lease)==3)
                d->leased=!strcmp(ip,d->ip);
        fclose(f);
    }
    f=status(i,"check");
    if (f) {
        if (fscanf(f,"%15s%11s%15s%15s",ip,d->loss,d->avg,d->answer)!=4 || strcmp(ip,d->gateway))
            d->loss[0]=d->avg[0]=d->answer[0]=0;
        fclose(f);
    }
    if (d->internet && (f=status(i,"internet"))) {
        long long stamp;
        if (fscanf(f,"%15s%lld%11s%15s%11s%15s%15s%15s",ip,&stamp,
                   d->ping_loss[0],d->ping_avg[0],d->ping_loss[1],d->ping_avg[1],
                   d->ncsi,d->web)!=8 || strcmp(ip,d->ip) || stamp>now || stamp<now-100)
            d->ncsi[0]=d->web[0]=0;
        fclose(f);
    }
}
