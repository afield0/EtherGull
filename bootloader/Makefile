# SPDX-License-Identifier: GPL-2.0-only
# Invoke with make -C bootloader. Keep this experiment out of the Linux image.
CROSS_COMPILE ?= $(abspath ../build/br/host/bin/arm-linux-)
OUT ?= ../build/bootloader
PYTHON ?= python3
CC := $(CROSS_COMPILE)gcc
OBJCOPY := $(CROSS_COMPILE)objcopy
NM := $(CROSS_COMPILE)nm
ARCH := -mcpu=cortex-a7 -marm -mfloat-abi=soft
CFLAGS := $(ARCH) -Os -std=c11 -Wall -Wextra -Werror -ffreestanding \
          -fno-stack-protector -fno-pie -fno-pic -fno-unwind-tables \
          -fno-asynchronous-unwind-tables -nostdinc
LDFLAGS := -nostdlib -static -Wl,--build-id=none,--no-undefined \
           -Wl,-T,sram.ld,-Map,$(OUT)/stage1.map

.PHONY: all test verify
all: verify

$(OUT):
	mkdir -p $@

$(OUT)/stage1.elf: entry.S stage1.c uart.c uart.h sram.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) $(LDFLAGS) entry.S stage1.c uart.c -o $@

$(OUT)/stage1.raw: $(OUT)/stage1.elf
	$(OBJCOPY) -O binary $< $@

$(OUT)/stage1.bin: $(OUT)/stage1.raw image.py
	$(PYTHON) image.py pack $< $@

verify: $(OUT)/stage1.bin $(OUT)/probe.bin $(OUT)/fel.bin $(OUT)/ddr.bin $(OUT)/memtest.bin $(OUT)/stage2.bin $(OUT)/chain.bin $(OUT)/launch.bin
	$(PYTHON) image.py verify $<

test: verify
	$(PYTHON) -B test_image.py $(OUT) $(NM) $(OBJCOPY)
	$(PYTHON) -B test_fel.py

.PHONY: emulate
emulate: verify ddr933
	$(PYTHON) -B test_image.py $(OUT) $(NM) $(OBJCOPY) --emulate
	$(PYTHON) -B test_fel.py

$(OUT)/probe.elf: probe.S uart.c uart.h probe.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -fpie -ffunction-sections -nostdlib -static \
	    -Wl,--build-id=none,--gc-sections,-T,probe.ld probe.S uart.c -o $@

$(OUT)/probe.bin: $(OUT)/probe.elf
	$(OBJCOPY) -O binary $< $@

$(OUT)/fel.elf: fel.S stage1.c uart.c uart.h fel.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -nostdlib -static -Wl,--build-id=none,-T,fel.ld \
	    fel.S stage1.c uart.c -o $@

$(OUT)/fel.bin: $(OUT)/fel.elf
	$(OBJCOPY) -O binary $< $@

$(OUT)/ddr.elf: fel.S ddr.c uart.c uart.h fel.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -nostdlib -static -Wl,--build-id=none,--defsym,ddr_test=1,-T,fel.ld \
	    fel.S ddr.c uart.c -o $@

$(OUT)/ddr.bin: $(OUT)/ddr.elf
	$(OBJCOPY) -O binary $< $@

$(OUT)/memtest.elf: fel.S memtest.c uart.c uart.h fel.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -nostdlib -static -Wl,--build-id=none,-T,fel.ld \
	    fel.S memtest.c uart.c -o $@

$(OUT)/memtest.bin: $(OUT)/memtest.elf
	$(OBJCOPY) -O binary $< $@

$(OUT)/stage2.elf: fel.S stage2.c uart.c uart.h fel.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -DSTAGE2 -ffunction-sections -nostdlib -static \
	    -Wl,--build-id=none,--gc-sections,--defsym,dram_stage=1,-T,fel.ld \
	    fel.S stage2.c uart.c -o $@

$(OUT)/stage2.bin: $(OUT)/stage2.elf
	$(OBJCOPY) -O binary $< $@

$(OUT)/chain.elf: fel.S ddr.c chain.c uart.c uart.h fel.ld Makefile $(OUT)/stage2.bin
	$(CC) $(CFLAGS) -DCHAIN -Wa,-I$(OUT) -nostdlib -static \
	    -Wl,--build-id=none,--defsym,ddr_test=1,-T,fel.ld \
	    fel.S ddr.c chain.c uart.c -o $@

$(OUT)/chain.bin: $(OUT)/chain.elf
	$(OBJCOPY) -O binary $< $@

# Extract just the entry instructions for offline rehearsal.
$(OUT)/linux-entry.o: linux-entry.S Makefile | $(OUT)
	$(CC) $(ARCH) -c $< -o $@

$(OUT)/linux-entry.bin: $(OUT)/linux-entry.o
	$(OBJCOPY) -O binary -j .text $< $@

.PHONY: linux-plan
linux-plan: $(OUT)/linux-entry.bin
	$(PYTHON) -B linux_handoff.py --rehearse $<

# Launched explicitly after the returning chain has completed.
$(OUT)/launch.elf: fel.S launch.c linux-entry.S uart.c uart.h fel.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -ffunction-sections -nostdlib -static \
	    -Wl,--build-id=none,--gc-sections,--defsym,linux_launch=1,-T,fel.ld \
	    fel.S launch.c linux-entry.S uart.c -o $@

$(OUT)/launch.bin: $(OUT)/launch.elf
	$(OBJCOPY) -O binary $< $@

# Returning SDHC reader for a stopped NAND U-Boot console.
$(OUT)/sd.elf: sd.c uart.c uart.h Makefile | $(OUT)
	$(CC) $(CFLAGS) -ffunction-sections -nostdlib -static \
	    -Wl,--build-id=none,--gc-sections,-e,sd_main,--section-start=.entry=0x42800000,-Ttext=0x42801000 \
	    sd.c uart.c -o $@

.PHONY: sd
sd: $(OUT)/sd.elf
	$(OBJCOPY) -O binary $< $(OUT)/sd.bin

$(OUT)/nand.elf: fel.S nand.c fel.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -nostdlib -static \
	    -Wl,--build-id=none,--defsym,linux_launch=1,-T,fel.ld fel.S nand.c -o $@

.PHONY: nand
nand: $(OUT)/nand.elf
	$(OBJCOPY) -O binary $< $(OUT)/nand.bin

DIRECT := boot_sd.c sd.c linux-entry.S uart.c
DIRECT_FLAGS := $(CFLAGS) -mno-unaligned-access -DDIRECT_BOOT -ffunction-sections \
                -nostdlib -static -Wl,--build-id=none,--gc-sections

$(OUT)/direct.elf: entry.S ddr.c $(DIRECT) uart.h sram.ld Makefile | $(OUT)
	$(CC) $(DIRECT_FLAGS) -Wl,-T,sram.ld entry.S ddr.c $(DIRECT) -o $@

$(OUT)/direct.bin: $(OUT)/direct.elf image.py
	$(OBJCOPY) -O binary $< $(OUT)/direct.raw
	$(PYTHON) -B image.py pack $(OUT)/direct.raw $@

$(OUT)/rehearse.elf: fel.S $(DIRECT) uart.h fel.ld Makefile | $(OUT)
	$(CC) $(DIRECT_FLAGS) -DFEL_REHEARSAL \
	    -Wl,--defsym,sd_launch=1,-T,fel.ld fel.S $(DIRECT) -o $@

$(OUT)/rehearse.bin: $(OUT)/rehearse.elf
	$(OBJCOPY) -O binary $< $@

.PHONY: direct
direct: $(OUT)/direct.bin $(OUT)/rehearse.bin
	$(PYTHON) -B image.py verify $(OUT)/direct.bin

.PHONY: test-direct
test-direct: direct
	$(PYTHON) -B test_direct.py $(OUT) $(NM)

# Separate experimental NAND target. Never insert this into an SD boot gap.
$(OUT)/permanent.elf: entry.S ddr.c $(DIRECT) nand.c selection.c selection.h uart.h sram.ld Makefile | $(OUT)
	$(CC) $(DIRECT_FLAGS) -DNAND_BOOT -Wl,-T,sram.ld entry.S ddr.c $(DIRECT) nand.c selection.c -o $@

$(OUT)/permanent.bin: $(OUT)/permanent.elf image.py
	$(OBJCOPY) -O binary $< $(OUT)/permanent.raw
	$(PYTHON) -B image.py pack $(OUT)/permanent.raw $@

.PHONY: permanent
permanent: $(OUT)/permanent.bin
	$(PYTHON) -B image.py verify $<
	$(PYTHON) -B bundle.py $(if $(filter 0,$(QUIET_NAND)),--no-quiet-nand)

.PHONY: test-selection
test-selection: permanent
	$(PYTHON) -B test_selection.py

.PHONY: audit
audit: $(OUT)/audit.bin
$(OUT)/audit.bin: fel.S audit.c nand.c selection.c selection.h fel.ld Makefile | $(OUT)
	$(CC) $(DIRECT_FLAGS) -DNAND_BOOT -DAUDIT -Wl,--defsym,audit_launch=1,--defsym,sd_launch=1,-T,fel.ld \
	    fel.S audit.c nand.c selection.c -o $(OUT)/audit.elf
	$(OBJCOPY) -O binary $(OUT)/audit.elf $@

.PHONY: test-audit
test-audit: audit
	$(PYTHON) -B test_audit.py $(OUT) $(NM)

# Optional compatibility reader pins only explicitly supplied local images.
.PHONY: compatibility
compatibility: permanent
	$(PYTHON) -B compat.py $(OUT)/compat_data.h ../out/boot.img $(REFERENCE)
	$(CC) $(DIRECT_FLAGS) -DNAND_BOOT -DPINNED_ANDROID -I$(OUT) -Wl,-T,sram.ld \
	    entry.S ddr.c $(DIRECT) nand.c selection.c compat.c -o $(OUT)/compat.elf
	$(OBJCOPY) -O binary $(OUT)/compat.elf $(OUT)/compat.raw
	$(PYTHON) -B image.py pack $(OUT)/compat.raw $(OUT)/compat.bin

.PHONY: rehearse-selection
rehearse-selection: compatibility
	$(CC) $(DIRECT_FLAGS) -DNAND_BOOT -DPINNED_ANDROID -I$(OUT) \
	    -Wl,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld fel.S rehearse_selection.c uart.c \
	    sd.c selection.c compat.c nand.c -o $(OUT)/select.elf
	$(OBJCOPY) -O binary $(OUT)/select.elf $(OUT)/select.bin

.PHONY: test-compat
test-compat: compatibility
	$(PYTHON) -B test_selection.py ../out/boot.img $(REFERENCE)

.PHONY: test-override
test-override: rehearse-selection
	$(PYTHON) -B test_sd_override.py $(OUT) $(NM)

.PHONY: nand-bench
nand-bench: compatibility
	$(CC) $(DIRECT_FLAGS) -DNAND_BOOT -DNAND_BENCH -DPINNED_ANDROID -I$(OUT) \
	    -Wl,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld fel.S nand_bench.c uart.c \
	    selection.c compat.c nand.c -o $(OUT)/nand-bench.elf
	$(OBJCOPY) -O binary $(OUT)/nand-bench.elf $(OUT)/nand-bench.bin

.PHONY: test-nand-bench
test-nand-bench: nand-bench
	$(PYTHON) -B test_nand_bench.py $(OUT) $(NM)

.PHONY: cpu-clock
cpu-clock: $(OUT)/cpu-clock.bin $(OUT)/clock-probe.bin
$(OUT)/clock-probe.bin: clock_probe.S Makefile | $(OUT)
	$(CC) $(ARCH) -c $< -o $(OUT)/clock-probe.o
	$(OBJCOPY) -O binary -j .text $(OUT)/clock-probe.o $@
$(OUT)/cpu-clock.bin: fel.S cpu_clock.c fel.ld Makefile | $(OUT)
	$(CC) $(CFLAGS) -nostdlib -static -Wl,--build-id=none,--defsym,audit_launch=1,--defsym,sd_launch=1,-T,fel.ld \
	    fel.S cpu_clock.c -o $(OUT)/cpu-clock.elf
	$(OBJCOPY) -O binary $(OUT)/cpu-clock.elf $@

.PHONY: test-cpu-clock
test-cpu-clock: cpu-clock
	$(PYTHON) -B test_cpu_clock.py $(OUT)/cpu-clock.bin

.PHONY: performance
performance: compatibility
	$(CC) $(DIRECT_FLAGS) -DNAND_BOOT -DNAND_BENCH -DPERF_LAUNCH -DPINNED_ANDROID -I$(OUT) \
	    -Wl,--defsym,perf_launch=1,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld \
	    fel.S performance.c cache.S uart.c sd.c selection.c compat.c nand.c -o $(OUT)/performance.elf
	$(OBJCOPY) -O binary $(OUT)/performance.elf $(OUT)/performance.bin

.PHONY: ddr933
ddr933: $(OUT)/chain933.bin
$(OUT)/chain933.bin: fel.S ddr.c chain.c uart.c uart.h fel.ld Makefile $(OUT)/stage2.bin
	$(CC) $(CFLAGS) -DCHAIN -DDDR933 -Wa,-I$(OUT) -nostdlib -static \
	    -Wl,--build-id=none,--defsym,ddr_test=1,-T,fel.ld \
	    fel.S ddr.c chain.c uart.c -o $(OUT)/chain933.elf
	$(OBJCOPY) -O binary $(OUT)/chain933.elf $@

.PHONY: lab-clocks
lab-clocks: $(OUT)/chain-fast.bin
$(OUT)/chain-fast.bin: fel.S ddr.c chain.c uart.c uart.h fel.ld Makefile $(OUT)/stage2.bin
	$(CC) $(CFLAGS) -DCHAIN -DFAST_BOOT -Wa,-I$(OUT) -nostdlib -static \
	    -Wl,--build-id=none,--defsym,ddr_test=1,-T,fel.ld \
	    fel.S ddr.c chain.c uart.c -o $(OUT)/chain-fast.elf
	$(OBJCOPY) -O binary $(OUT)/chain-fast.elf $@

.PHONY: test-performance
test-performance: performance
	$(PYTHON) -B test_performance.py $(OUT) $(NM)

.PHONY: spi-trial
spi-trial: compatibility
	$(CC) $(DIRECT_FLAGS) -DNAND_BOOT -DNAND_BENCH -DPERF_LAUNCH -DSPI_TRIAL -DPINNED_ANDROID -I$(OUT) \
	    -Wl,--defsym,spi_trial=1,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld \
	    fel.S performance.c cache.S uart.c spi_trial.c sd.c selection.c compat.c nand.c -o $(OUT)/spi-trial.elf
	$(OBJCOPY) -O binary $(OUT)/spi-trial.elf $(OUT)/spi-trial.bin

.PHONY: test-spi-trial
test-spi-trial: spi-trial
	$(PYTHON) -B test_spi_trial.py $(OUT) $(NM)

FAST_FLAGS := $(DIRECT_FLAGS) -DFAST_BOOT -DNAND_BOOT -DNAND_BENCH -DPERF_LAUNCH -DSPI_TRIAL -DPINNED_ANDROID -I$(OUT)
FAST_MEDIA := fast.c cache.S spi_trial.c sd.c selection.c compat.c nand.c
.PHONY: fast
fast: compatibility
	$(CC) $(FAST_FLAGS) -Wl,-T,sram.ld entry.S ddr.c cpu_clock.c boot_sd.c linux-entry.S uart.c $(FAST_MEDIA) -o $(OUT)/fast.elf
	$(OBJCOPY) -O binary $(OUT)/fast.elf $(OUT)/fast.raw
	$(PYTHON) -B image.py pack $(OUT)/fast.raw $(OUT)/fast.bin
	$(CC) $(FAST_FLAGS) -Wl,--defsym,fast_select_launch=1,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld \
	    fel.S rehearse_selection.c uart.c $(FAST_MEDIA) -o $(OUT)/fast-select.elf
	$(OBJCOPY) -O binary $(OUT)/fast-select.elf $(OUT)/fast-select.bin

.PHONY: test-psci
test-psci: | $(OUT)
	$(CC) $(CFLAGS) -c psci.c -o $(OUT)/psci.o
	test -z "$$($(NM) -u $(OUT)/psci.o)"
	cc -std=c11 -Wall -Wextra -Werror -O2 psci.c test_psci.c -o $(OUT)/test-psci
	$(OUT)/test-psci

.PHONY: test-fast
test-fast: fast
	$(PYTHON) -B test_fast.py $(OUT) $(NM)

.PHONY: test-panel
test-panel: | $(OUT)
	cc -std=c11 -Wall -Wextra -Werror test_panel.c -o $(OUT)/test-panel
	$(OUT)/test-panel

.PHONY: fast-boot
fast-boot: fast
	$(CC) $(FAST_FLAGS) -DFEL_REHEARSAL -Wl,--defsym,fast_boot_launch=1,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld \
	    fel.S boot_sd.c linux-entry.S uart.c $(FAST_MEDIA) -o $(OUT)/fast-boot.elf
	$(OBJCOPY) -O binary $(OUT)/fast-boot.elf $(OUT)/fast-boot.bin

.PHONY: test-fast-boot
test-fast-boot: fast-boot
	$(PYTHON) -B test_reload.py $(OUT) $(NM)

.PHONY: test-secondary
test-secondary: cpu-snapshot | $(OUT)
	$(CC) $(CFLAGS) -nostdlib -static -Wl,--build-id=none,-T,probe.ld secondary.S -o $(OUT)/secondary.elf
	$(OBJCOPY) -O binary $(OUT)/secondary.elf $(OUT)/secondary.bin
	$(PYTHON) -B test_secondary.py $(OUT) $(NM)

.PHONY: cpu-snapshot
cpu-snapshot: | $(OUT)
	$(CC) $(DIRECT_FLAGS) -Wl,--defsym,snapshot_launch=1,-T,fel.ld fel.S cpu_snapshot.c -o $(OUT)/cpu-snapshot.elf
	$(OBJCOPY) -O binary $(OUT)/cpu-snapshot.elf $(OUT)/cpu-snapshot.bin

.PHONY: test-release
test-release: test-secondary
	$(CC) $(DIRECT_FLAGS) -Wl,--defsym,core_launch=1,-T,fel.ld fel.S release.c -o $(OUT)/release.elf
	$(OBJCOPY) -O binary $(OUT)/release.elf $(OUT)/release.bin
	$(PYTHON) -B test_release.py $(OUT)

.PHONY: fast-card
fast-card: | $(OUT)
	$(CC) $(DIRECT_FLAGS) -DFAST_BOOT -DNAND_BOOT -DSD_ONLY -Wl,-T,sram.ld entry.S ddr.c cpu_clock.c $(DIRECT) fast.c cache.S selection.c -o $(OUT)/fast-card.elf
	$(OBJCOPY) -O binary $(OUT)/fast-card.elf $(OUT)/fast-card.raw
	$(PYTHON) -B image.py pack $(OUT)/fast-card.raw $(OUT)/fast-card.bin
	$(PYTHON) -B bundle.py --standalone

# The actual image under test must have been built with build-standalone-sd.sh --fast.
.PHONY: test-fast-card
test-fast-card:
	$(PYTHON) -B test_fast_card.py $(OUT) $(NM)

# Explicit FEL-only helper. Never linked into a ROM image or a read-only probe.
.PHONY: boot0-update
boot0-update: | $(OUT)
	$(CC) $(CFLAGS) -ffunction-sections -fno-inline -DBOOT0_UPDATE -nostdlib -static \
	    -Wl,--build-id=none,--gc-sections,--defsym,update_launch=1,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld \
	    fel.S nand.c selection.c -o $(OUT)/boot0-update.elf
	$(OBJCOPY) -O binary $(OUT)/boot0-update.elf $(OUT)/boot0-update.bin

# Experimental SRAM -> DDR boot image. Use an explicit set of pins to keep
# the running NAND kernel eligible for four-core boot across OS rebuilds.
.PHONY: ddr-selector test-ddr-selector
# The public loader accepts EG01 only. Legacy Android pins must be explicit.
ifeq ($(EG01_ONLY),1)
SELECT_FLAGS = $(filter-out -DPINNED_ANDROID,$(FAST_FLAGS))
SELECT_MEDIA = $(filter-out compat.c,$(FAST_MEDIA))
else
SELECT_FLAGS = -I"$(PINS)" $(FAST_FLAGS)
SELECT_MEDIA = $(FAST_MEDIA)
endif
ddr-selector: | $(OUT)
ifneq ($(EG01_ONLY),1)
	test -s "$(PINS)/compat_data.h"
endif
	$(CC) $(SELECT_FLAGS) -DDDR_SELECTOR \
	    -Wl,--defsym,fast_select_launch=1,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld \
	    fel.S rehearse_selection.c uart.c $(SELECT_MEDIA) -o $(OUT)/ddr-media.elf
	$(OBJCOPY) -O binary $(OUT)/ddr-media.elf $(OUT)/ddr-media.bin
	$(CC) $(SELECT_FLAGS) $(NAND_EXTRA) -Wa,-I$(OUT) -Wl,-T,sram.ld entry.S ddr.c cpu_clock.c boot_sd.c \
	    linux-entry.S uart.c ddr_selector.c ddr_selector.S $(if $(findstring -DDDR_CAL,$(NAND_EXTRA)),nand.c) $(SPLASH_SRC) -o $(OUT)/ddr-selector.elf
	$(OBJCOPY) -O binary $(OUT)/ddr-selector.elf $(OUT)/ddr-selector.raw
	$(PYTHON) -B image.py pack $(OUT)/ddr-selector.raw $(OUT)/ddr-selector.bin

test-ddr-selector: ddr-selector
	$(PYTHON) -B test_fast.py $(OUT) $(NM) ddr-selector
	$(PYTHON) -B test_ddr_media.py $(OUT) $(NM) "$(PINS)"

.PHONY: test-fel-reset
test-fel-reset: test-ddr-selector
	$(CC) $(ARCH) -Wa,-I$(OUT) -c fel_reset.S -o $(OUT)/fel-reset.o
	$(OBJCOPY) -j .text -O binary $(OUT)/fel-reset.o $(OUT)/fel-reset.bin
	$(PYTHON) -B test_fel_reset.py $(OUT)

# Persistent ROM entry and a separate, RAM-only SD benchmark.
.PHONY: fel-card sd-trial test-bench
fel-card: | $(OUT)
	$(CC) $(DIRECT_FLAGS) -DFEL_CARD -Wl,-T,sram.ld entry.S -o $(OUT)/fel-card.elf
	$(OBJCOPY) -O binary $(OUT)/fel-card.elf $(OUT)/fel-card.raw
	$(PYTHON) -B image.py pack $(OUT)/fel-card.raw $(OUT)/fel-card.bin

.PHONY: lab-card
# Extended mixed-copy testing still finds intermittent faults at 933 MHz.
# Keep calibration available for FEL experiments without enabling it by default.
LAB_DDR ?= -DDDR_SAFE
lab-card:
	$(MAKE) sd-trial OUT=../build/upstream/loader CARD_EXTRA="-DLAB_CARD $(LAB_DDR)"

CARD_FLAGS := $(DIRECT_FLAGS) $(CARD_EXTRA) -DFAST_BOOT -DNAND_BOOT -DSD_ONLY -DDDR_SELECTOR
sd-trial: | $(OUT)
	$(CC) $(CARD_FLAGS) -Wl,--defsym,fast_select_launch=1,--defsym,sd_launch=1,--defsym,select_launch=1,-T,fel.ld \
	    fel.S rehearse_selection.c uart.c fast.c cache.S sd.c selection.c -o $(OUT)/card-media.elf
	$(OBJCOPY) -O binary $(OUT)/card-media.elf $(OUT)/card-media.bin
	$(CC) $(CARD_FLAGS) -Wa,-I$(OUT) -Wl,-T,sram.ld entry.S ddr.c cpu_clock.c boot_sd.c \
	    linux-entry.S uart.c ddr_selector.c ddr_selector.S $(if $(findstring -DDDR_CAL,$(CARD_EXTRA)),nand.c) $(SPLASH_SRC) -o $(OUT)/ddr-card.elf
	$(OBJCOPY) -O binary $(OUT)/ddr-card.elf $(OUT)/ddr-card.raw
	$(PYTHON) -B image.py pack $(OUT)/ddr-card.raw $(OUT)/ddr-card.bin
	$(CC) $(ARCH) -DSD_ONLY -Wa,-I$(OUT) -c fel_reset.S -o $(OUT)/fel-reset-sd.o
	$(OBJCOPY) -j .text -O binary $(OUT)/fel-reset-sd.o $(OUT)/fel-reset-sd.bin

test-bench:
	$(PYTHON) -B test_fast.py $(OUT) $(NM) sd-trial
	$(PYTHON) -B test_fast_card.py $(OUT) $(NM) sd-trial
	$(PYTHON) -B test_fel_reset.py $(OUT) sd-trial
	$(PYTHON) -B test_bench.py

.PHONY: test-lab-card test-lab-nand
test-lab-card:
	$(PYTHON) -B test_fast_card.py ../build/upstream/loader $(NM) lab
	$(PYTHON) -B test_fast.py ../build/upstream/loader $(NM) sd-trial
	$(PYTHON) -B test_fel_reset.py ../build/upstream/loader sd-trial

test-lab-nand: ddr-selector
	$(PYTHON) -B test_ddr_media.py $(OUT) $(NM) "$(PINS)" lab

.PHONY: splash-trial
HOSTCC ?= cc
RV_PREFIX ?= riscv64-unknown-elf-
SPLASH := ../experimental/splash
SOUT := ../build/splash
splash-trial: splash-firmware
	$(MAKE) sd-trial OUT=$(SOUT) CARD_EXTRA="-DLAB_CARD $(LAB_DDR) -DE907_SPLASH $(SPLASH_TEST)" \
	    SPLASH_SRC="$(SPLASH)/arm.c $(SPLASH)/embed.S -I."

.PHONY: splash-firmware splash-nand
splash-firmware:
	mkdir -p $(SOUT)
	$(HOSTCC) $(ART_FLAGS) -Os -I../src $(SPLASH)/art.c ../src/graphics.c -o $(SOUT)/art
	$(SOUT)/art > $(SOUT)/splash.rle
	$(RV_PREFIX)gcc $(ART_FLAGS) -march=rv32imc_zicsr -mabi=ilp32 -ffreestanding -nostdlib -Wall -Werror -Os \
	    -Wl,--build-id=none,--no-relax,-T,$(SPLASH)/rv.ld -Wa,-I$(SOUT) \
	    $(SPLASH)/start.S $(SPLASH)/rv.c -o $(SOUT)/rv.elf
	$(RV_PREFIX)objcopy -O binary $(SOUT)/rv.elf $(SOUT)/rv.bin

.PHONY: upstream-nand test-upstream-nand
upstream-nand:
	$(MAKE) splash-nand NAND_OUT=../build/upstream-nand EG01_ONLY=1

test-upstream-nand:
	$(PYTHON) -B test_fel_reset.py ../build/upstream-nand
	$(PYTHON) -B test_splash.py ../build/upstream-nand $(NM) nand-lab
	$(PYTHON) -B test_ddr_media.py ../build/upstream-nand $(NM) upstream

NAND_OUT ?= ../build/splash-nand
splash-nand:
	$(MAKE) splash-firmware SOUT=$(NAND_OUT) ART_FLAGS=-DCOMPACT
	$(MAKE) ddr-selector OUT=$(NAND_OUT) NAND_EXTRA="-DE907_SPLASH -DDDR_SAFE -mthumb" \
	    SPLASH_SRC="$(SPLASH)/arm.c $(SPLASH)/embed.S -I."
	$(CC) $(ARCH) -Wa,-I$(NAND_OUT) -c fel_reset.S -o $(NAND_OUT)/fel-reset.o
	$(OBJCOPY) -j .text -O binary $(NAND_OUT)/fel-reset.o $(NAND_OUT)/fel-reset.bin

.PHONY: calibrated-nand
calibrated-nand:
	$(MAKE) splash-firmware SOUT=../build/calibrated-nand ART_FLAGS=-DCOMPACT
	$(MAKE) ddr-selector OUT=../build/calibrated-nand NAND_EXTRA="-DE907_SPLASH -DDDR_CAL -mthumb" \
	    SPLASH_SRC="$(SPLASH)/arm.c $(SPLASH)/embed.S -I."

	$(PYTHON) -B pack_trial.py ../build/calibrated-nand
	$(CC) $(CFLAGS) -DFEL_LZ4 -include ../build/calibrated-nand/size.h -Wa,-I../build/calibrated-nand \
	    -nostdlib -static -Wl,--build-id=none,-Ttext=0x48000,-e,fel_reset \
	    fel_reset.S fel_lz4.c -o ../build/calibrated-nand/reset.elf
	$(OBJCOPY) -O binary ../build/calibrated-nand/reset.elf ../build/calibrated-nand/fel-reset.bin
	test $$(wc -c <../build/calibrated-nand/fel-reset.bin) -le 16128

.PHONY: test-splash
test-splash:
	$(PYTHON) -B test_fel_reset.py $(SOUT) sd-trial
	$(PYTHON) -B test_splash.py $(SOUT) $(NM)

.PHONY: splash-ram
splash-ram:
	$(CC) $(CFLAGS) -mthumb -I. -Wa,-I../build/splash-nand -nostdlib -static \
	    -Wl,--build-id=none,--defsym,fast_boot_launch=1,--defsym,sd_launch=1,-T,fel.ld \
	    fel.S $(SPLASH)/rehearse.c $(SPLASH)/arm.c $(SPLASH)/embed.S uart.c linux-entry.S \
	    -o ../build/splash-nand/ram.elf
	$(OBJCOPY) -O binary ../build/splash-nand/ram.elf ../build/splash-nand/ram.bin

.PHONY: test-splash-sd test-splash-nand
test-splash-sd: test-splash
	$(PYTHON) -B test_fast_card.py $(SOUT) $(NM) splash

test-splash-nand:
	$(PYTHON) -B test_fel_reset.py ../build/splash-nand
	$(PYTHON) -B test_splash.py ../build/splash-nand $(NM) nand
	$(PYTHON) -B test_ddr_media.py $(OUT) $(NM) "$(PINS)" splash


.PHONY: test-ddr-cal
test-ddr-cal: | $(OUT)
	$(HOSTCC) -O2 -Wall -Wextra -Werror test_ddr_record.c -o $(OUT)/test-ddr-record
	$(OUT)/test-ddr-record
