# Direct-cable test network

Keep the Lume powered from PoE. Connect its second jack (`eth1`) **directly** to a dedicated Linux USB Ethernet adapter. Never connect the test adapter to a switch or shared network. The fixture sends router and switch advertisements on the wire even when DHCP is disabled.

## Set up the board

Use firmware with the `eth0` and `eth1` profile options. Older builds reject these keys. Copy [ethergull.ini](ethergull.ini) to the root of the first FAT32 partition on a data card before boot, or supply it in a [temporary FEL boot](../../experimental/lume/README.md#temporary-network-profile). The profile keeps PoE power, turns off eth0 data and runs Active checks on eth1. The expected speed, advertised VLAN and gateway are 1000 Mb/s, 42 and 192.0.2.1.

## Run all six cases

Use a Linux host with iproute2, dnsmasq and Python 3 with pyserial. On Debian install `iproute2 dnsmasq-base python3-serial`. Close other serial monitors and leave the root console at the default shell prompt. Substitute your USB adapter name from `ip -br addr`. It must be up, unbridged and free of assigned networks and IPv4 routes. Leave your normal uplink alone.

```sh
sudo -v
python3 tests/bench/check.py enx020000000001 --serial /dev/ttyUSB0
```

Repeat `--case NAME` to select a subset. The checker reads the profile and eth1 MAC over serial at 115200 baud, cycles eth1 between tests and reads the actual diagnostic results from RAM. It checks for zero transmitted packets on eth0 and fresh LLDP and CDP reports from EtherGull-Lab, Gi0/2, VLAN 42. Allow several minutes.

| Case | Expected result |
| --- | --- |
| normal | DHCP 192.0.2.42 for 600 s, IPv6 SLAAC, gateway ping and reverse DNS, both simulated pings succeed, HTTP portal result NONE |
| portal | HTTP 302 produces POSSIBLE |
| offline | Gateway, DNS and local HTTP still work, both simulated public pings show 100% loss |
| no-gateway | Lease without a default route, local checks SKIPPED |
| no-dns | Gateway responds, reverse DNS and portal lookup fail |
| no-dhcp | Discovery still works, DHCP requests receive no lease |

## Hold a scenario on the LCD

Read the second jack's MAC from the board. Use lowercase and substitute it below. No serial connection is needed for this command.

```sh
sudo tests/bench/run.sh enx020000000001 02:00:00:00:00:02 normal 120
```

The last argument is seconds. Ctrl-C ends the fixture early. For a fresh lease after changing scenarios, briefly disconnect and reconnect the **second** cable. The board can retain old results until link loss or the next check.

The runner temporarily moves only the USB adapter into a network namespace with no uplink. DHCPv4 serves only the supplied MAC. DNS has no upstream resolver. The namespace answers 1.1.1.1 and 8.8.8.8 locally and serves the HTTP connectivity probe. VLAN 42 is advertised, with untagged data. There is no public Internet, time server or fake TLS certificate. HTTPS can show WAIT then CLOCK on a fresh boot. The checker does not assert HTTPS success. [Offline tests](../internet.sh) cover HTTPS outcomes separately.

On normal exit the runner stops the services and returns the adapter to the host. No forwarding or persistent network configuration is needed.

## Capture and repeated boots

On a direct cable, run `sudo python3 -I tests/bench/wire.py enx020000000001 active` to check that the PC sees incoming traffic in Active mode. Repeat with `silent` starting before a Silent boot. The counter records incoming frame types, link time and capture drops. Only Ethernet headers are read. A linked interval with zero frames and zero drops is required for Silent. This observes only the jack connected to the PC.

For the dedicated Gi17 bench only, `python3 tests/bench/cold-boots.py build/cold-run` cycles power 50 times. It requires a working `ssh gi17` forced command, the serial console, default Active mode, no card and a running NAND boot. Each cycle saves its UART trace and timings in a new directory. A failed boot, retry or firmware change stops the run. The first DDR message starts the timer, so the values exclude PoE negotiation.

## Soak monitoring

Run `python3 -B tests/bench/soak.py build/soak.jsonl` at the default serial prompt after a stable NAND boot. The PC must remain awake and connected for 24 hours. Use a fresh log name. For a short check, add `--minutes 1 --interval 15`. The monitor copies the checksum worker into RAM and verifies it, checks uptime, CPUs, temperatures, display interrupts, watchdog, kernel messages, port counters and Internet status. It starts a four-core checksum batch at the beginning and once per hour. It flags resets and changed link or error counters. Review the JSON lines for temperature peaks and Internet results. The test occupies the serial console until finished. Use `python3 tests/bench/report.py build/soak.jsonl` or pass a cold-boot directory to summarize results while a test is running.

## Optional public Internet test

The six automated cases always run offline. For a separate **live** check of port 2 through the PC’s IPv4 Internet connection, use the same direct cable and port-2-only profile. This test makes external requests. On the tested Debian host it also needs `passt` (for pasta), `util-linux`, `nftables`, working unprivileged user namespaces and sudo access for the duration. Run as a regular user.

```sh
sudo -v
tests/bench/uplink.sh enx020000000001 02:00:00:00:00:02 120
```

Substitute the USB adapter and the board's eth1 MAC. This helper supplies DHCP and pins DNS answers for the four probe hostnames to public IPv4 addresses resolved on the PC at startup. The temporary namespace permits the board's two ping targets, NTP, Microsoft HTTP and HTTPS. It uses pasta for outbound traffic, with no host port forwarding. It leaves the host's firewall and default route alone. The board still verifies TLS. Check for zero loss, portal NONE and HTTPS PASS on the board. This test exercises selected Internet endpoints through a proxy and does not test an upstream DHCP server, real VLAN tags or general Internet routing. For fresh DHCP after switching fixtures, bounce eth1 or reconnect the second cable. Keep the PoE cable connected.

## Read both PHYs over SSH

Use a [card with an SSH public key](../../experimental/lume/README.md#ssh-from-a-card)
and Development mode for the direct laptop link. Leave both data ports enabled
if you want both samples. No DHCP server is needed with IPv6 link-local SSH.
Include the laptop interface scope in the address, for example
`fe80::1234%enx00249b7227b0`. Verify the per-boot SSH host key before use.

From the repository root after building the userspace toolchain, set `BOARD`
to the board address and use your configured SSH identity.

```sh
build/br/host/bin/arm-linux-gcc -Os -Wall -Wextra -s tests/bench/phy-status.c -o build/phy-status
ssh "gull@$BOARD" 'umask 077 && cat >phy-status && chmod 700 phy-status' <build/phy-status
ssh "gull@$BOARD" 'sudo -n ./phy-status'
```

The probe uses read-only MII ioctls on running interfaces. It skips gigabit
receiver diagnostics when negotiation or link is incomplete, speed differs,
or test mode or internal loopback is active. A disabled interface may return
an ioctl error. The other interface is still sampled.

On the [MAE0621A](https://datasheet.lcsc.com/datasheet/pdf/5833ccf2763ac7078998bb4905d15a03.pdf?productCode=C49308069#page=37),
register 10 reports the local clock role, local and partner receiver status,
and an idle error count that saturates at 255. These are snapshots. Linux
also reads PHY status, so do not treat samples as lifetime totals. Compare
with carrier changes, CRC errors and a checked data transfer. A clean sample
does not identify cable pinout, length or individual pair faults.
