// SPDX-License-Identifier: GPL-2.0-only
#pragma once
// AArch32, single cluster. Only for a coherent, shareable monitor mapping.
enum { CPU_ON32=0x84000003u, AFFINITY_INFO32=0x84000004u };
enum { ONLINE, OFFLINE, PENDING };
enum { UNSUPPORTED=-1, INVALID=-2, ALREADY_ON=-4, ON_PENDING=-5, FAILED=-6 };
struct cpu_slot {
    unsigned state, entry, context;
};
struct cluster {
    struct cpu_slot cpu[4];
    // Must release into a trusted trampoline, never directly to the caller.
    // Failure means the core was definitely held in reset.
    int (*release)(unsigned id);
};
int psci_request(struct cluster *, unsigned fn, unsigned id, unsigned arg, unsigned context);
int psci_arrive(struct cluster *, unsigned id, unsigned *entry, unsigned *context);
