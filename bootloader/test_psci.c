// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "psci.h"
static unsigned calls, allow;
static struct cluster c;
static int release(unsigned id)
{
    ++calls;
    assert(psci_request(&c,AFFINITY_INFO32,id,0,0)==PENDING);
    assert(psci_request(&c,CPU_ON32,id,0x43100000,0)==ON_PENDING);
    return allow;
}

int main(void)
{
    unsigned pc=0x40008000, addr, ctx;
    for (unsigned i=1;i<4;i++) c.cpu[i].state=OFFLINE;
    assert(psci_request(&c,CPU_ON32,1,pc,0)==UNSUPPORTED);
    c.release=release;
    assert(psci_request(&c,0x84000000,0,0,0)==UNSUPPORTED);
    assert(psci_request(&c,CPU_ON32,0,pc,0)==ALREADY_ON);
    assert(psci_request(&c,CPU_ON32,4,pc,0)==INVALID);
    assert(psci_request(&c,CPU_ON32,0x101,pc,0)==INVALID);
    assert(psci_request(&c,CPU_ON32,1,pc+1,0)==INVALID);
    assert(psci_request(&c,CPU_ON32,1,0x48000000,0)==INVALID);
    assert(psci_request(&c,CPU_ON32,1,0x40000,0)==INVALID);
    assert(!calls);
    assert(psci_request(&c,CPU_ON32,1,pc,0)==FAILED);
    assert(!psci_arrive(&c,1,&addr,&ctx));
    allow=1;
    for (unsigned i=1;i<4;i++) {
        assert(psci_request(&c,AFFINITY_INFO32,i,0,0)==OFFLINE);
        assert(!psci_request(&c,CPU_ON32,i,pc,i+42));
        assert(psci_arrive(&c,i,&addr,&ctx) && addr==pc && ctx==i+42);
        assert(!psci_arrive(&c,i,&addr,&ctx));
        assert(psci_request(&c,AFFINITY_INFO32,i,0,0)==ONLINE);
        assert(psci_request(&c,CPU_ON32,i,pc,0)==ALREADY_ON);
    }
    assert(calls==4);
}
