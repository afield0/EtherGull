// SPDX-License-Identifier: GPL-2.0-only
/* T153 THS. Calibration layout and conversion from the sun8iw22 BSP.
 * Both channels are on the SoC. No control loop or clock throttling. */
#include <linux/devm-helpers.h>
#include <linux/hwmon.h>

struct lume_thermometer {
    void __iomem *regs, *ccu;
    struct delayed_work work;
    int trim[2], sum[2], value[2], peak[2];
    unsigned int samples;
};

static void lume_sample(struct work_struct *work)
{
    struct lume_thermometer *t =
        container_of(to_delayed_work(work), struct lume_thermometer, work);
    int i, raw[2];

    for (i = 0; i < 2; i++) {
        raw[i] = readl(t->regs + 0xc0 + i*4);
        if (raw[i] <= 0 || raw[i] >= 4095) {
            t->samples = 0;
            t->sum[0] = t->sum[1] = 0;
            WRITE_ONCE(t->value[0], INT_MIN);
            WRITE_ONCE(t->value[1], INT_MIN);
            goto again;
        }
    }
    writel(3, t->regs + 0x20);
    for (i = 0; i < 2; i++)
        t->sum[i] += raw[i] > 1707 ? (2800 - raw[i] - t->trim[i]) * 56 :
                                      (2980 - raw[i] - t->trim[i]) * 51;
    if (++t->samples == 10) {
        for (i = 0; i < 2; i++) {
            int mean = t->sum[i] / 10;
            WRITE_ONCE(t->peak[i], max(t->peak[i], mean));
            WRITE_ONCE(t->value[i], mean);
            t->sum[i] = 0;
        }
        t->samples = 0;
    }
again:
    schedule_delayed_work(&t->work, msecs_to_jiffies(100));
}

static int lume_temp_read(struct device *dev, enum hwmon_sensor_types type,
                          u32 attr, int channel, long *val)
{
    struct lume_thermometer *t = dev_get_drvdata(dev);
    *val = attr == hwmon_temp_highest ? READ_ONCE(t->peak[channel]) :
                                         READ_ONCE(t->value[channel]);
    return *val == INT_MIN ? -ENODATA : 0;
}

static int lume_temp_label(struct device *dev, enum hwmon_sensor_types type,
                           u32 attr, int channel, const char **str)
{
    *str = channel ? "DDR" : "CPU";
    return 0;
}

static const struct hwmon_ops lume_temp_ops = {
    .visible = 0444,
    .read = lume_temp_read,
    .read_string = lume_temp_label,
};
#define LUME_TEMP_ATTRS (HWMON_T_INPUT | HWMON_T_HIGHEST | HWMON_T_LABEL)
static const struct hwmon_channel_info * const lume_temp_channels[] = {
    HWMON_CHANNEL_INFO(temp, LUME_TEMP_ATTRS, LUME_TEMP_ATTRS), NULL
};
static const struct hwmon_chip_info lume_temp_chip = {
    .ops = &lume_temp_ops, .info = lume_temp_channels,
};

static void lume_temp_stop(void *data)
{
    struct lume_thermometer *t = data;
    writel(0, t->regs + 4);
    writel(0, t->ccu + 0xfe4);
    writel(0, t->ccu + 0xfd8);
}

static int lume_temp_start(struct platform_device *pdev, void __iomem *ccu)
{
    struct device *dev = &pdev->dev, *hw;
    struct lume_thermometer *t;
    void __iomem *sid;
    int i, ft, code[2], err;
    u32 a, b;

    if (!platform_get_resource(pdev, IORESOURCE_MEM, 6))
        return 0; /* Older DTB */
    t = devm_kzalloc(dev, sizeof(*t), GFP_KERNEL);
    if (!t)
        return -ENOMEM;
    t->regs = devm_platform_ioremap_resource(pdev, 6);
    if (IS_ERR(t->regs))
        return PTR_ERR(t->regs);
    sid = devm_platform_ioremap_resource(pdev, 7);
    if (IS_ERR(sid))
        return PTR_ERR(sid);
    a = readl(sid);
    b = readl(sid + 4);
    ft = (a >> 12) & 4095;
    code[0] = a & 4095;
    code[1] = (a >> 24) | ((b & 31) << 8);
    for (i = 0; i < 2; i++) {
        if (!ft || ft >= 4095 || !code[i] || code[i] >= 4095)
            return -ENODATA;
        t->trim[i] = ((2800 - code[i]) * 56 - ft * 100) / 56;
        t->value[i] = t->peak[i] = INT_MIN;
    }
    if (readl(ccu + 0xfd8) || readl(ccu + 0xfdc) || readl(ccu + 0xfe4))
        return -EBUSY;
    t->ccu = ccu;
    writel(BIT(31), ccu + 0xfd8);
    writel(BIT(16), ccu + 0xfe4);
    writel(BIT(16) | 1, ccu + 0xfe4);
    writel((479 << 16) | 47, t->regs);
    writel(7, t->regs + 0x30);
    writel(0, t->regs + 8);
    writel(3, t->regs + 0x20);
    writel(3, t->regs + 4);
    err = devm_add_action_or_reset(dev, lume_temp_stop, t);
    if (err)
        return err;
    err = devm_delayed_work_autocancel(dev, &t->work, lume_sample);
    if (err)
        goto stop;
    hw = devm_hwmon_device_register_with_info(dev, "lume", t, &lume_temp_chip, NULL);
    if (IS_ERR(hw)) {
        err = PTR_ERR(hw);
        goto stop;
    }
    schedule_delayed_work(&t->work, msecs_to_jiffies(100));
    return 0;
stop:
    devm_release_action(dev, lume_temp_stop, t);
    return err;
}
