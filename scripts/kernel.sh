#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
sdk=$root/build/sdk
k=$sdk/kernel/linux-5.10-origin
board=$sdk/device/config/chips/t153/configs/luckfox_lume/linux-5.10-origin
obj=$root/build/kernel
export KERNEL_SRC="$k" BSP_TOP=bsp/ ARCH=arm
export CROSS_COMPILE="$root/build/br/host/opt/ext-toolchain/bin/arm-linux-"
test -s "$root/build/br/images/rootfs.cpio.gz"
mkdir -p "$obj/include"
printf '#define AW_BSP_VERSION "%s"\n' "$(git -C "$sdk/bsp" rev-parse --short=12 HEAD)" > "$obj/include/sunxi-autogen.h"
[[ -e "$k/bsp" ]] || ln -s ../../bsp "$k/bsp"
cp "$board/buildroot_linux_defconfig" "$obj/.config"
"$k/scripts/config" --file "$obj/.config" \
    --set-str INITRAMFS_SOURCE "$root/build/br/images/rootfs.cpio.gz" \
    --set-str LOCALVERSION "-ethergull" \
    -e BLK_DEV_INITRD -e RD_GZIP -e DEVTMPFS -e TMPFS \
    -e IKCONFIG -e IKCONFIG_PROC -e GPIO_CDEV -e SPI_SPIDEV -e PACKET -e UNIX \
    -d AW_VIDEO_SUNXI_VIN -d AW_G2D -d BACKLIGHT_WAVESHARE -d AW_DRM \
    -d DRM -d SOUND -d MEDIA_SUPPORT -d DEBUG_INFO \
    -d AW_REMOTEPROC -d AW_RPMSG_CTRL -d AW_RPMSG_LITE_TEST \
    -d AW_MTD -d MTD -d MTD_UBI -d UBIFS_FS -d AW_MTD_SPINAND \
    -d AW_REMOTEPROC_E907_BOOT -d AW_REMOTEPROC_ARM_BOOT -d AW_REMOTEPROC_E907_AXI_MONITOR \
    -m AW_STMMAC_ETH -m AW_DWMAC_SUNXI -e STMMAC_ETH -e STMMAC_PLATFORM \
    -d DWMAC_SUNXI -d DWMAC_SUN8I -d AW_STMMAC_SELFTESTS \
    -d TOUCHSCREEN_GT9XX -d WIRELESS -d CFG80211 -d AW_RFKILL -d RFKILL -d RFKILL_GPIO \
    --set-val CONSOLE_LOGLEVEL_DEFAULT 4 \
    -d NFS_FS -d NFSD -d CIFS -d BT -d WLAN \
    -d INPUT_TOUCHSCREEN -d TOUCHSCREEN_GSLX680NEW -d AW_INPUT_SENSORINIT \
    -d AIC8800_WLAN_SUPPORT -d AIC8800_BTLPM_SUPPORT
make -C "$k" O="$obj" olddefconfig
make -C "$k" O="$obj" -j8 "CFLAGS_platsmp.o=-include $PWD/bootloader/lume_smp.h" zImage modules
mkdir -p "$root/build/modules/lib/modules"
"${CROSS_COMPILE}strip" --strip-debug "$obj/bsp/drivers/stmmac/sunxi-stmmac.ko" \
    -o "$root/build/modules/lib/modules/sunxi-stmmac.ko"
