# EtherGull v0.1.0 release checklist

Target a microSD-first public beta for the Luckfox Lume. Keep the NAND installer experimental until backup and restoration have been tested on hardware. Retain the 1,008 MHz CPU and 480 MHz DDR3 settings for the beta.

## Release work

1. [x] Review, commit and push the current firmware, GPL loader, build scripts and documentation.
2. [ ] Run a 24–48 hour soak on the final NAND image. Record uptime, temperatures, display activity, memory checks, watchdog, Ethernet counters and kernel warnings. The earlier 9 h 50 min run used a different build.
3. [x] Build and test Linux 6.18, the GPL loaders and the complete microSD image without the Luckfox SDK, private images or board backups.
4. [ ] Replace the development ID with a release version and source revision. Package the compressed card image, checksums, corresponding source, build instructions and dependency notices. Check for private keys and board-specific data. Add automated build and test coverage.
5. [ ] Develop a USB FEL installer that works without UART, identifies supported boards, verifies backups and checks every write. Test factory restoration and interrupted updates before publishing a NAND installation kit.
6. [ ] Complete hardware validation below, reconcile documentation and wiring instructions, tag the tested commit and publish release notes with known limitations.

## Hardware validation

- [ ] Repeat SD and NAND starts with the exact release artifacts. Three [card-free starts](../experimental/lume/README.md#sdk-free-nand-validation) passed on the SDK-free NAND build from `ac3c0c3`.
- [ ] Run 50 consecutive PoE cold starts and record failures or retries.
- [ ] Exercise cable removal and reconnection, DHCP failure, missing gateway and Internet outage.
- [ ] Verify Silent mode with an independent packet capture.
- [ ] Check missing and malformed card configuration, default Active mode and card-key SSH access.
- [x] Check non-PoE DHCP, SLAAC, LLDP, CDP, DNS and simulated connectivity on the [isolated bench](../tests/bench/) with eth0 disabled and PoE power.
- [ ] Confirm public Internet and verified HTTPS on the non-PoE jack alone. Gigabit carrier passed with both jacks linked. Check LCD and network port selection after failover.
- [ ] Repeat on another Lume if available.

## Later work

Investigate DDR3 timing margin at 933 MHz, higher CPU clocks, further boot optimisations, more network diagnostics and an enclosure.
