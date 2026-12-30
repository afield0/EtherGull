#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
cd "$(dirname "$0")/.."
command -v lz4 >/dev/null || { echo 'Install lz4 to build the 6.18 kernel' >&2; exit 1; }
target=$PWD/build/br/target
https=$PWD/build/internet/overlay/usr
if [[ ! -x build/br/host/bin/arm-linux-gcc || ! -x $target/bin/busybox || ! -x $https/bin/eg-curl || ! -s $https/share/ethergull/ca.pem ]]; then
    scripts/build-userspace.sh
fi
if [[ -x build/br/host/bin/m4 ]]; then export M4="$PWD/build/br/host/bin/m4"; fi
lab=$PWD/build/upstream
src=$lab/linux-6.18.71
obj=$lab/obj
spec=$PWD/experimental/lume
mkdir -p "$obj" "$lab/images"
if [[ ! -d $src ]]; then
    (
        cd "$lab"
        if [[ ! -f linux-6.18.71.tar.xz ]]; then
            curl -fSL --retry 2 https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.71.tar.xz -o linux-6.18.71.tar.xz.part
            mv linux-6.18.71.tar.xz.part linux-6.18.71.tar.xz
        fi
        echo 'd11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536  linux-6.18.71.tar.xz' | sha256sum -c -
        tar xf linux-6.18.71.tar.xz
    )
fi
# The zero-context patch is specific to the pinned upstream driver.
spi=$src/drivers/spi/spi-sun6i.c
if [[ $(sha256sum "$spi" | cut -d' ' -f1) == a16d0d59cee546542096c4ac299e511551ccf1634d25b81e6e5a8c73547ea1c4 ]]; then
    patch --batch --forward -d "$src" -p1 <"$spec/spi-reset.patch"
fi
if [[ $(sha256sum "$spi" | cut -d' ' -f1) == 02cf79c63fdd0106b56889d4ee1cd645bfef54cb90108e3f511808c3f57eb7a6 ]]; then
    patch --batch --forward -d "$src" -p1 <"$spec/spi-nand.patch"
fi
echo "706c1d7a2e1fc0525135b561b6e4e22e60b7c1145c8d2ec171ce658207a065c1  $spi" | sha256sum -c -
export ARCH=arm CROSS_COMPILE="$PWD/build/br/host/opt/ext-toolchain/bin/arm-linux-"
[[ -x build/dev/dropbearmulti ]] || scripts/build-dev-ssh.sh
[[ -x build/dev/sudo ]] || scripts/build-lume-sudo.sh
"$PWD/build/br/host/bin/arm-linux-gcc" -Wall -Wextra -Werror -Os -s "$spec/ubi.c" -o "$lab/eg-ubi"
"$PWD/build/br/host/bin/arm-linux-gcc" -Wall -Wextra -Werror -Os -s "$spec/boot-volume.c" -o "$lab/eg-boot-volume"
version=$(scripts/firmware-version.sh)
"$PWD/build/br/host/bin/arm-linux-gcc" -std=gnu11 -DEG_BOOT_SPLASH "-DEG_VERSION=\"6.18 ${version#DEV }\"" -Wall -Wextra -Werror -Os -s \
    src/lcd.c src/pattern.c src/graphics.c src/screen.c src/link.c src/decode.c src/listen.c src/diagnostics.c \
    -lpcap -lgpiod -o "$lab/eg-lcd"
cat >"$lab/initramfs.list" <<LIST
dir /bin 755 0 0
dir /dev 755 0 0
nod /dev/console 600 0 0 c 5 1
dir /lib 755 0 0
dir /proc 755 0 0
dir /sys 755 0 0
dir /tmp 1777 0 0
file /bin/busybox $target/bin/busybox 755 0 0
slink /bin/sh busybox 777 0 0
file /lib/libc.so $target/lib/libc.so 755 0 0
slink /lib/ld-musl-armhf.so.1 libc.so 777 0 0
dir /run 755 0 0
dir /mnt 755 0 0
file /lib/libpcap.so.1 $(realpath "$target/usr/lib/libpcap.so.1") 755 0 0
file /lib/libgpiod.so.2 $(realpath "$target/usr/lib/libgpiod.so.2") 755 0 0
file /bin/eg-lcd $lab/eg-lcd 755 0 0
dir /etc 755 0 0
dir /sbin 755 0 0
dir /home 755 0 0
dir /root 700 0 0
dir /var 755 0 0
slink /var/run /run 777 0 0
file /etc/passwd $spec/passwd 644 0 0
file /etc/group $spec/group 644 0 0
file /etc/sudoers $spec/sudoers 440 0 0
file /bin/sudo $PWD/build/dev/sudo 4755 0 0
file /bin/dropbear $PWD/build/dev/dropbearmulti 755 0 0
slink /bin/dropbearkey dropbear 777 0 0
slink /bin/scp dropbear 777 0 0
file /bin/eg-temp $spec/eg-temp 755 0 0
file /bin/eg-ssh $spec/eg-ssh 755 0 0
file /sbin/reboot $spec/reboot 755 0 0
slink /sbin/eg-fel reboot 777 0 0
file /sbin/eg-ubi $spec/eg-ubi 755 0 0
file /sbin/eg-boot-volume $lab/eg-boot-volume 700 0 0
file /sbin/eg-attach $lab/eg-ubi 755 0 0
dir /usr 755 0 0
slink /usr/bin /bin 777 0 0
dir /usr/share 755 0 0
dir /usr/share/udhcpc 755 0 0
dir /usr/share/udhcpc/default.script.d 755 0 0
dir /usr/share/ethergull 755 0 0
file /usr/share/ethergull/ca.pem $https/share/ethergull/ca.pem 644 0 0
file /usr/share/udhcpc/default.script $target/usr/share/udhcpc/default.script 755 0 0
file /usr/share/udhcpc/default.script.d/eg-lease $PWD/firmware/overlay/usr/share/udhcpc/default.script.d/eg-lease 755 0 0
file /bin/eg-curl $https/bin/eg-curl 755 0 0
file /sbin/ip $target/sbin/ip 755 0 0
file /sbin/ethtool $target/usr/sbin/ethtool 755 0 0
slink /sbin/ifconfig /bin/busybox 777 0 0
file /init $spec/init 755 0 0
LIST
for tool in eg-port-macs eg-profile eg-network eg-internet eg-check eg-v6; do
    echo "file /bin/$tool $PWD/firmware/overlay/usr/bin/$tool 755 0 0" >>"$lab/initramfs.list"
done
cp "$spec/defconfig" "$obj/.config"
"$src/scripts/config" --file "$obj/.config" --set-str INITRAMFS_SOURCE "$lab/initramfs.list"
make -s -C "$src" O="$obj" olddefconfig
kernel=(make -s -C "$src" O="$obj" -j8 "CFLAGS_platsmp.o=-include $PWD/bootloader/lume_smp.h -include $spec/io.h")
# A clean module build needs the built-in symbol table. Relink the final
# initramfs after the matching NAND module exists.
if [[ ! -f "$obj/vmlinux.symvers" ]]; then "${kernel[@]}" vmlinux; fi
"${kernel[@]}" modules
"${CROSS_COMPILE}strip" --strip-debug -o "$lab/spinand.ko" "$obj/drivers/mtd/nand/spi/spinand.ko"
echo "file /lib/spinand.ko $lab/spinand.ko 644 0 0" >>"$lab/initramfs.list"
"${kernel[@]}" zImage
dtc -I dts -O dtb -o "$lab/images/lume.dtb" "$spec/lume.dts"
cp "$obj/arch/arm/boot/zImage" "$lab/images/"
(cd "$lab/images" && sha256sum zImage lume.dtb >SHA256SUMS)
python3 -B bootloader/lab_media.py
