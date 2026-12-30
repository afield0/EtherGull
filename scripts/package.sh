#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p out build/unpacked
grep -qw lume_boot_secondary build/kernel/System.map
grep -qx CONFIG_SMP=y build/kernel/.config
cp build/kernel/arch/arm/boot/zImage out/
cp build/br/images/rootfs.cpio.gz out/
cmp out/rootfs.cpio.gz build/kernel/usr/initramfs_inc_data
gzip -t out/rootfs.cpio.gz
grep -qx 'CONFIG_AW_DWMAC_SUNXI=m' build/kernel/.config
if grep -Eq '^CONFIG_(WIRELESS|CFG80211|TOUCHSCREEN_GT9XX|AW_DRM|BACKLIGHT_WAVESHARE)=[ym]' build/kernel/.config; then
    echo "Unexpected peripheral driver enabled" >&2
    exit 1
fi
# The factory monitor must remain responsible for CPU startup under U-Boot.
test "$(fdtget out/lume.dtb /psci method)" = smc
for cpu in 0 1 2 3; do
    test "$(fdtget out/lume.dtb "/cpus/cpu@$cpu" enable-method)" = psci
done
test "$(fdtget -tx out/lume.dtb /memory@40000000 reg)" = "0 40000000 0 8000000"
test "$(fdtget out/lume.dtb "$(fdtget out/lume.dtb /__symbols__ twi5)/gt9xx" status)" = disabled
for key in SPI_SPIDEV AW_SPI_NG AW_SERIAL_CONSOLE GPIO_CDEV BLK_DEV_INITRD RD_GZIP; do
    grep -qx "CONFIG_$key=y" build/kernel/.config
done
grep -qx '# CONFIG_MTD is not set' build/kernel/.config
for key in spi0 uart8 spi1 gmac0 gmac1 panel_0 dsi0 dsi0combophy de dlcd0 vo0 lvds0 ws_backlight; do
    path=$(fdtget out/lume.dtb /__symbols__ "$key")
    case "$key" in spi1|gmac0|gmac1) expected=okay ;; *) expected=disabled ;; esac
    test "$(fdtget out/lume.dtb "$path" status)" = "$expected"
done
for key in gmac0_phy0 gmac1_phy1; do
    path=$(fdtget out/lume.dtb /__symbols__ "$key")
    test "$(fdtget -tu out/lume.dtb "$path" reset-assert-us)" = 100000
    test "$(fdtget -tu out/lume.dtb "$path" reset-deassert-us)" = 150000
done
# Reserve space for ARM decompressor relocation below the DTB at 0x42000000.
size=$(stat -c %s out/zImage)
# XMODEM staging at 0x43100000 must end before the first vdev buffer.
(( 0x43100000 + ((size + 1023) / 1024) * 1024 <= 0x43c00000 ))
(( $(stat -c %s out/lume.dtb) <= 0x40000 ))
raw=$(stat -c %s build/kernel/arch/arm/boot/Image)
(( 0x8000 + raw + size + 0x100000 < 0x2000000 ))
mkbootimg --header_version 2 --pagesize 2048 --board sun8i_arm --cmdline "loglevel=4 ethergull_source=uboot-nand" \
    --base 0x40000000 --kernel_offset 0x8000 --dtb_offset 0x2000000 \
    --kernel out/zImage --dtb out/lume.dtb -o out/boot.img
# Stay below the Lume's logical boot partition as well as its UBI capacity.
(( $(stat -c %s out/boot.img) <= 19600 * 512 ))
unpack_bootimg --boot_img out/boot.img --out build/unpacked
cmp out/zImage build/unpacked/kernel
cmp out/lume.dtb build/unpacked/dtb
cd out
sha256sum boot.img zImage lume.dtb rootfs.cpio.gz > SHA256SUMS
sha256sum -c SHA256SUMS
