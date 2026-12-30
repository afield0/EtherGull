/* SPDX-License-Identifier: GPL-2.0-only */
/* Built-in ARM CPU enable method for the direct T153 Linux boot.
 * No monitor, hotplug, suspend or firmware calls. Start each CPU only once. */
#include <linux/init.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/of.h>
#include <linux/smp.h>
#include <asm/smp_plat.h>

static void __iomem *lume_idle;
static void __iomem *lume_cluster;

#define LUME_READ(a) readl(lume_idle + ((a) - 0x07050000))
#define LUME_WRITE(a, v) writel((v), lume_idle + ((a) - 0x07050000))
#define LUME_BARRIER() dsb(sy)
#include "power.h"

static void __init lume_prepare_cpus(unsigned int max_cpus)
{
    if (max_cpus < 2 || !of_machine_is_compatible("allwinner,t153"))
        return;
    lume_idle = ioremap(0x07050000, 0x2000);
    lume_cluster = ioremap(0x09010000, 0x1000);
    if (!lume_idle || !lume_cluster || !enable_sequence()) {
        pr_err("EtherGull CPU sequencer preflight failed\n");
        if (lume_idle)
            iounmap(lume_idle);
        if (lume_cluster)
            iounmap(lume_cluster);
        lume_idle = NULL;
        lume_cluster = NULL;
        return;
    }
    pr_info("EtherGull native SMP ready\n");
}

static int lume_boot_secondary(unsigned int cpu, struct task_struct *idle)
{
    u32 id = cpu_logical_map(cpu);
    u32 offset = id * 4, value;
    u32 target = __pa_symbol(secondary_startup);

    if (!lume_idle || !lume_cluster || !id || id > 3 || cpu != id ||
        target < 0x40000000 || target >= 0x48000000 || (target & 3))
        return -EINVAL;
    if (!sequence_ready() || readl(lume_idle + 0x70 + offset) ||
        readl(lume_idle + 0x1050 + offset) != 255 ||
        readl(lume_idle + 0x1080 + offset) != 1 ||
        readl(lume_cluster + 0x60 + offset) != 0x20006)
        return -EBUSY;
    writel(target, lume_idle + 0x70 + offset);
    dsb(sy);
    if (readl(lume_idle + 0x70 + offset) != target)
        return -EIO;
    writel(0x10001, lume_idle + 0x1080 + offset);
    dsb(sy);
    return readl_poll_timeout_atomic(lume_idle + 0x1080 + offset, value,
                                     !(value & BIT(16)), 1, 100000);
}

static const struct smp_operations lume_smp_ops __initconst = {
    .smp_prepare_cpus = lume_prepare_cpus,
    .smp_boot_secondary = lume_boot_secondary,
};
CPU_METHOD_OF_DECLARE(lume_smp, "ethergull,t153-smp", &lume_smp_ops);
