# EtherGull v0.1.0 release checklist

Target a microSD-first public beta for the Luckfox Lume. Keep the NAND installer experimental until backup and restoration have been tested on hardware. Retain the 1,008 MHz CPU and 480 MHz DDR3 settings for the beta.

## Release work

1. [x] Review, commit and push the current firmware, GPL loader, build scripts and documentation.
2. [ ] Run a 24–48 hour soak on the final NAND image. Record uptime, temperatures, display activity, memory checks, watchdog, Ethernet counters and kernel warnings. A [24-hour monitor](../tests/bench/README.md#soak-monitoring) started on NAND build `73671049` on 2026-12-30 and stopped before completion.
3. [x] Build and test Linux 6.18, the GPL loaders and the complete microSD image without the Luckfox SDK, private images or board backups.
4. [x] Build [versioned card candidates](card-release.md) with source, dependency notices, compressed images and checksums. The local 0.1.0-rc1 build from `0a356c74` passed ARM tests and checks for private keys and personal configuration. A GitHub Actions workflow runs the clean build and tests.
5. [ ] Finish the NAND installer. The [USB-only rehearsal](../bootloader/README.md#usb-only-boot-backup-and-update-rehearsal) passed on an already migrated Lume. Test the actual USB write, factory migration, restoration and interrupted updates on recovery hardware before publishing a NAND kit.
6. [ ] Complete hardware validation below, reconcile documentation and wiring instructions, tag the tested commit and publish release notes with known limitations.

## Hardware validation

- [ ] Repeat SD and NAND starts with the exact release artifacts. RC1 passed six simulated network cases and the live checks with its kernel running in RAM. The operator confirmed one successful RC1 boot from a physical microSD card with the Active profile. Serial was disconnected, so no boot log was captured.
- [x] Run 50 consecutive PoE cold starts. All 50 passed on NAND `73671049` with zero DDR or SD retries. See the [timings](../experimental/lume/README.md#port-selection-build).
- [x] Exercise carrier loss and reconnection by lowering and raising the PC’s USB adapter. The LCD service and active tests moved to eth0. The [fixture](../tests/bench/) covered no DHCP, no gateway, no DNS, HTTP redirect and unreachable public ping targets.
- [x] Verify Silent mode with an independent [wire capture](../tests/bench/README.md#capture-and-repeated-boots). Using the NAND kernel over FEL with both links enabled, the PC saw zero incoming frames and zero drops in 120 seconds (74.7 s linked on eth1). Both MAC transmit counters stayed at zero. The board received LLDP and CDP. An Active control produced six IPv4 frames.
- [x] Confirm card-free Active on the installed NAND system. Exercise missing, malformed and oversized files with a synthetic card.
- [ ] Check physical card detection, invalid profiles, Silent and Development startup and card-key SSH access.
- [x] Check non-PoE DHCP, SLAAC, LLDP, CDP, DNS and simulated connectivity on the [isolated bench](../tests/bench/) with eth0 disabled and PoE power.
- [x] Confirm public Internet and verified HTTPS on the non-PoE jack alone. RC1 booted over FEL with eth0 down. Both public pings showed zero loss, portal NONE and HTTPS PASS through the [restricted uplink](../tests/bench/README.md#optional-public-internet-test). The PoE port transmitted zero packets.
- [x] Exercise Ed25519 login as `gull` and passwordless sudo on RC1 over the direct cable using a temporary RAM key and a pinned host key. This excludes reading the key from FAT32.
- [ ] Repeat on another Lume if available.

## Later work

Investigate DDR3 timing margin at 933 MHz, higher CPU clocks, further boot optimisations, more network diagnostics and an enclosure.
