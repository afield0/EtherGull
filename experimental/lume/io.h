// SPDX-License-Identifier: GPL-2.0-only
/* Lume RAM lab only. Fixed board pin assignments, no general pin mux ABI. */
#include <linux/clk-provider.h>
#include <linux/delay.h>
#include <linux/gpio/driver.h>
#include <linux/platform_device.h>
#include <linux/phy.h>
#include <linux/reset-controller.h>
#include "temperature.h"

struct lume_io {
    void __iomem *pio, *ccu, *sid, *fel;
    struct gpio_chip gpio;
    struct reset_controller_dev resets;
    spinlock_t lock;
};

static void lume_field(void __iomem *reg, u32 mask, u32 value)
{
    writel((readl(reg) & ~mask) | (value & mask), reg);
}

static void __iomem *lume_bank(struct lume_io *io, unsigned int pin)
{
    return io->pio + 0x80 * (1 + pin / 32);
}

static void lume_mux(struct lume_io *io, unsigned int pin, u32 func)
{
    unsigned int shift = (pin % 8) * 4;
    lume_field(lume_bank(io, pin) + (pin % 32) / 8 * 4, 15u << shift, func << shift);
}

static int lume_valid(struct gpio_chip *gc, unsigned long *mask, unsigned int n)
{
    bitmap_zero(mask, n);
    set_bit(3 * 32 + 16, mask); /* backlight */
    set_bit(6 * 32 + 14, mask); /* data/command */
    set_bit(6 * 32 + 15, mask); /* LCD reset */
    return 0;
}

static int lume_get(struct gpio_chip *gc, unsigned int pin)
{
    return !!(readl(lume_bank(gpiochip_get_data(gc), pin) + 0x10) & BIT(pin % 32));
}

static int lume_set(struct gpio_chip *gc, unsigned int pin, int value)
{
    writel(BIT(pin % 32), lume_bank(gpiochip_get_data(gc), pin) + (value ? 0x14 : 0x18));
    return 0;
}

static int lume_output(struct gpio_chip *gc, unsigned int pin, int value)
{
    struct lume_io *io = gpiochip_get_data(gc);
    unsigned long flags;
    spin_lock_irqsave(&io->lock, flags);
    lume_set(gc, pin, value);
    lume_mux(io, pin, 1);
    spin_unlock_irqrestore(&io->lock, flags);
    return 0;
}

static int lume_direction(struct gpio_chip *gc, unsigned int pin)
{
    void __iomem *bank = lume_bank(gpiochip_get_data(gc), pin);
    u32 mode = readl(bank + (pin % 32) / 8 * 4) >> (pin % 8 * 4);
    return (mode & 15) == 1 ? GPIO_LINE_DIRECTION_OUT : GPIO_LINE_DIRECTION_IN;
}

/* MAE0621AQ3CI supplies the external 125 MHz transmit reference.
 * Restore the original MDIO page before the generic PHY driver resumes. */
static int lume_phy_clock(struct phy_device *phy)
{
    int page, old, ret, restore;

    phy_lock_mdio_bus(phy);
    page = __phy_read(phy, 31);
    if (page < 0) {
        ret = page;
        goto out;
    }
    ret = __phy_write(phy, 31, 0xa43);
    if (!ret) {
        old = __phy_read(phy, 0x19);
        if (old < 0)
            ret = old;
        else if (old != 0x823) {
            phydev_info(phy, "Lume enabling 125 MHz output (was %#x)\n", old);
            ret = __phy_write(phy, 0x19, 0x823);
        }
    }
    restore = __phy_write(phy, 31, page);
    if (!ret)
        ret = restore;
out:
    phy_unlock_mdio_bus(phy);
    return ret;
}

static void lume_rgmii(struct lume_io *io, unsigned int first, unsigned int count,
                       unsigned int mux)
{
    unsigned int pin;

    for (pin = first; pin < first + count; pin++) {
        void __iomem *bank = lume_bank(io, pin);
        unsigned int shift = 4 * (pin % 8);
        lume_field(bank + 0x20 + (pin % 32) / 8 * 4, 15u << shift, 3u << shift);
        lume_field(bank + 0x30, 3u << (2 * (pin % 16)), 1u << (2 * (pin % 16)));
        lume_mux(io, pin, mux);
    }
}

/* Both PHYs share the first MAC's MDIO bus. Drive their reset lines
 * together and wait for both before MDIO is allowed to enumerate. */
static int lume_ethernet(struct platform_device *pdev, struct lume_io *io)
{
    void __iomem *cfg[2];
    int i;
    if (readl(io->ccu + 0xa0) != 0xb8216310)
        return -EINVAL;
    for (i = 0; i < 2; i++) {
        cfg[i] = devm_platform_ioremap_resource(pdev, 2 + i);
        if (IS_ERR(cfg[i]))
            return PTR_ERR(cfg[i]);
    }
    writel(BIT(8) | BIT(11), io->pio + 0x198);
    lume_mux(io, 2 * 32 + 8, 1);
    lume_mux(io, 2 * 32 + 11, 1);
    lume_rgmii(io, 4, 11, 4);           /* PA4..14 */
    lume_rgmii(io, 10 * 32 + 6, 5, 11); /* PK6..10 */
    lume_rgmii(io, 6 * 32, 14, 5);      /* PG0..13 */
    for (i = 0; i < 2; i++) {
        void __iomem *clk = io->ccu + 0x1400 + i * 16;
        u32 rx = i ? 8 : 3;
        lume_field(io->ccu + 0x5c0, BIT(13+i), BIT(13+i));
        lume_field(io->ccu + 0x5e0, BIT(11+i), BIT(11+i));
        lume_field(io->ccu + 0x5e4, BIT(12+i), BIT(12+i));
        writel(BIT(31) | 5, clk); /* 150 MHz / 6 for PHY */
        writel(BIT(31), clk + 4); /* PTP oscillator */
        lume_field(clk + 12, BIT(16) | 1, BIT(16) | 1);
        udelay(10);
        /* External RGMII, split TX delay 10, board-specific RX tap. */
        writel(BIT(16) | (2 << 10) | (rx << 5) | 5, cfg[i]);
    }
    msleep(100);
    writel(BIT(8) | BIT(11), io->pio + 0x194);
    msleep(150);
    return phy_register_fixup_for_uid(0x7b744412, 0xffffffff, lume_phy_clock);
}

static int lume_reset_set(struct reset_controller_dev *rc, unsigned long id, bool release)
{
    struct lume_io *io = container_of(rc, struct lume_io, resets);
    static const u16 offset[] = {0xf0c, 0xd0c, 0x140c, 0x141c, 0xf04};
    u32 mask = (id == 2 || id == 3) ? BIT(17) : BIT(16);
    if (id >= ARRAY_SIZE(offset))
        return -EINVAL;
    lume_field(io->ccu + offset[id], mask, release ? mask : 0);
    udelay(5);
    return 0;
}

static int lume_assert(struct reset_controller_dev *rc, unsigned long id)
{
    return lume_reset_set(rc, id, false);
}

static int lume_deassert(struct reset_controller_dev *rc, unsigned long id)
{
    return lume_reset_set(rc, id, true);
}

static int lume_pulse(struct reset_controller_dev *rc, unsigned long id)
{
    int err = lume_assert(rc, id);
    return err ? err : lume_deassert(rc, id);
}

static const struct reset_control_ops lume_reset_ops = {
    .assert = lume_assert, .deassert = lume_deassert, .reset = lume_pulse,
};

/* The production MAC derivation uses these four public ID words. */
static ssize_t chip_id_show(struct device *dev, struct device_attribute *attr, char *buf)
{
    struct lume_io *io = dev_get_drvdata(dev);
    return sysfs_emit(buf, "%08x%08x%08x%08x\n", readl(io->sid), readl(io->sid + 4),
                      readl(io->sid + 8), readl(io->sid + 12));
}
static DEVICE_ATTR_RO(chip_id);
/* The GPL loader consumes this one-shot request before DDR training. */
static ssize_t fel_request_store(struct device *dev, struct device_attribute *attr,
                                 const char *buf, size_t count)
{
    struct lume_io *io = dev_get_drvdata(dev);
    if (!sysfs_streq(buf, "efex"))
        return -EINVAL;
    if (readl(io->fel))
        return -EBUSY;
    writel(0x5a, io->fel);
    if (readl(io->fel) != 0x5a)
        return -EIO;
    return count;
}
static DEVICE_ATTR_WO(fel_request);
static struct attribute *lume_id_attrs[] = {
    &dev_attr_chip_id.attr, &dev_attr_fel_request.attr, NULL
};
static const struct attribute_group lume_id_group = { .attrs = lume_id_attrs };

static int lume_io_probe(struct platform_device *pdev)
{
    struct device *dev = &pdev->dev;
    struct lume_io *io;
    struct clk_hw *sd;
    int err, i;

    io = devm_kzalloc(dev, sizeof(*io), GFP_KERNEL);
    if (!io)
        return -ENOMEM;
    spin_lock_init(&io->lock);
    io->pio = devm_platform_ioremap_resource(pdev, 0);
    if (IS_ERR(io->pio))
        return PTR_ERR(io->pio);
    io->ccu = devm_platform_ioremap_resource(pdev, 1);
    if (IS_ERR(io->ccu))
        return PTR_ERR(io->ccu);

    io->sid = devm_platform_ioremap_resource(pdev, 4);
    if (IS_ERR(io->sid))
        return PTR_ERR(io->sid);
    io->fel = devm_platform_ioremap_resource(pdev, 5);
    if (IS_ERR(io->fel))
        return PTR_ERR(io->fel);
    platform_set_drvdata(pdev, io);
    err = devm_device_add_group(dev, &lume_id_group);
    if (err)
        return err;

    /* SPI0, PC0..5. Match the ROM loader oscillator profile. */
    lume_field(io->pio + 0x1b0, 0xfff, 0x555);
    for (i = 0; i < 6; i++)
        lume_mux(io, 2 * 32 + i, 3);
    writel(1, io->ccu + 0xf04);
    writel(BIT(31), io->ccu + 0xf00);

    /* SPI1, PD10 CS, PD11 CLK, PD12 MOSI. Keep PD13 disconnected. */
    lume_field(io->pio + 0x230, 3 << 20, 1 << 20);
    for (i = 10; i <= 12; i++)
        lume_mux(io, 3 * 32 + i, 4);
    writel(1, io->ccu + 0xf0c);
    writel(BIT(31) | 23, io->ccu + 0xf08); /* oscillator / 24 */

    /* SDHC0, PF0..5, preserve PF6 and above. New timing divides by two. */
    lume_field(io->pio + 0x330, 0xfff, 0x455);
    lume_field(io->pio + 0x300, 0xffffff, 0x222222);
    lume_field(io->ccu + 0x5c0, BIT(5), BIT(5));
    writel(1, io->ccu + 0xd0c);
    writel(BIT(31) | 29, io->ccu + 0xd00);
    sd = devm_clk_hw_register_divider(dev, "lume-sd", "lume-sd-base", 0,
                                     io->ccu + 0xd00, 0, 5, 0, &io->lock);
    if (IS_ERR(sd))
        return PTR_ERR(sd);
    err = devm_of_clk_add_hw_provider(dev, of_clk_hw_simple_get, sd);
    if (err)
        return err;
    io->resets.ops = &lume_reset_ops;
    io->resets.of_node = dev->of_node;
    err = lume_ethernet(pdev, io);
    if (err)
        return err;
    io->resets.nr_resets = 5;
    err = devm_reset_controller_register(dev, &io->resets);
    if (err)
        return err;
    io->gpio = (struct gpio_chip) {
        .parent = dev, .label = "3604000.pinctrl", .base = -1, .ngpio = 224,
        .init_valid_mask = lume_valid, .get = lume_get, .set = lume_set,
        .get_direction = lume_direction, .direction_output = lume_output,
    };
    err = lume_temp_start(pdev, io->ccu);
    if (err)
        dev_warn(dev, "temperature monitoring unavailable: %d\n", err);
    return devm_gpiochip_add_data(dev, &io->gpio, io);
}

static const struct of_device_id lume_io_match[] = {
    { .compatible = "ethergull,lume-lab-io" }, {}
};
static struct platform_driver lume_io_driver = {
    .probe = lume_io_probe,
    .driver = { .name = "lume-lab-io", .of_match_table = lume_io_match,
                .suppress_bind_attrs = true },
};
builtin_platform_driver(lume_io_driver);
