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

verify: $(OUT)/stage1.bin $(OUT)/probe.bin $(OUT)/fel.bin $(OUT)/ddr.bin $(OUT)/memtest.bin $(OUT)/stage2.bin $(OUT)/chain.bin
	$(PYTHON) image.py verify $<

test: verify
	$(PYTHON) -B test_image.py $(OUT) $(NM) $(OBJCOPY)
	$(PYTHON) -B test_fel.py

.PHONY: emulate
emulate: verify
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

# Deliberately separate from every board image and USB command.
$(OUT)/linux-entry.o: linux-entry.S Makefile | $(OUT)
	$(CC) $(ARCH) -c $< -o $@

$(OUT)/linux-entry.bin: $(OUT)/linux-entry.o
	$(OBJCOPY) -O binary -j .text $< $@

.PHONY: linux-plan
linux-plan: $(OUT)/linux-entry.bin
	$(PYTHON) -B linux_handoff.py --rehearse $<
