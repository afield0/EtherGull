// SPDX-License-Identifier: GPL-2.0-only
// Subset for testing CPU bring-up. Do not advertise a PSCI version to Linux
// until the exception vector, platform release and power calls are installed.
#include "psci.h"
enum { CLAIMED=3, STARTING=4 };

int psci_request(struct cluster *c, unsigned fn, unsigned id, unsigned arg, unsigned context)
{
    if (fn!=CPU_ON32 && fn!=AFFINITY_INFO32) return UNSUPPORTED;
    if (id>=4) return INVALID;
    struct cpu_slot *s=&c->cpu[id];
    if (fn==AFFINITY_INFO32) {
        if (arg) return INVALID; // level zero only
        unsigned state=__atomic_load_n(&s->state,__ATOMIC_ACQUIRE);
        return state==CLAIMED || state==STARTING ? PENDING : (int)state;
    }
    // Only word-aligned ARM Linux entry points in Lume DDR are supported.
    if ((arg&3) || arg<0x40000000 || arg>=0x48000000) return INVALID;
    if (!id) return ALREADY_ON;
    if (!c->release) return UNSUPPORTED;
    unsigned before=OFFLINE;
    if (!__atomic_compare_exchange_n(&s->state,&before,CLAIMED,0,
                                     __ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
        return before==ONLINE ? ALREADY_ON : ON_PENDING;
    s->entry=arg;
    s->context=context;
    __atomic_store_n(&s->state,PENDING,__ATOMIC_RELEASE);
    if (c->release(id)) return 0;
    __atomic_store_n(&s->state,OFFLINE,__ATOMIC_RELEASE);
    return FAILED;
}

int psci_arrive(struct cluster *c, unsigned id, unsigned *entry, unsigned *context)
{
    if (!id || id>=4) return 0;
    struct cpu_slot *s=&c->cpu[id];
    unsigned before=PENDING;
    if (!__atomic_compare_exchange_n(&s->state,&before,STARTING,0,
                                     __ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return 0;
    *entry=s->entry;
    *context=s->context;
    __atomic_store_n(&s->state,ONLINE,__ATOMIC_RELEASE);
    return 1;
}
