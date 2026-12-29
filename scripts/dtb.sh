#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sdk=build/sdk
k=$sdk/kernel/linux-5.10-origin
board=$sdk/device/config/chips/t153/configs/luckfox_lume/linux-5.10-origin
obj=build/kernel
mkdir -p out
cat > "$obj/ethergull.dts" <<'DTS'
#include "board.dts"
&{/memory@40000000} { reg = <0 0x40000000 0 0x08000000>; };
&panel_0 { status = "disabled"; };
&dsi0 { status = "disabled"; };
&dsi0combophy { status = "disabled"; };
&de { status = "disabled"; };
&dlcd0 { status = "disabled"; };
&vo0 { status = "disabled"; };
&lvds0 { status = "disabled"; };
&ws_backlight { status = "disabled"; };
&twi5 { gt9xx { status = "disabled"; }; };
&spi0 { status = "disabled"; };
&uart8 { status = "disabled"; };
&spi1 { status = "okay"; };
/* Shared MDIO probes reset these PHYs serially. Keep the Lume's 150 ms
 * post-reset recovery and allow 100 ms assertion on each reset line. */
&gmac0_phy0 { reset-assert-us = <100000>; };
&gmac1_phy1 { reset-assert-us = <100000>; };
DTS
cpp -nostdinc -I "$board" -I "$k/include" -I "$sdk/bsp/include" \
    -I "$sdk/bsp/configs/linux-5.10-origin" -include "$obj/include/generated/autoconf.h" \
    -undef -D__DTS__ -x assembler-with-cpp "$obj/ethergull.dts" > "$obj/ethergull.pp.dts"
"$obj/scripts/dtc/dtc" -@ -I dts -O dtb -o out/lume.dtb "$obj/ethergull.pp.dts"
