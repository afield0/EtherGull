# EtherGull 0.1.0 microSD candidate

For the Luckfox Lume with the documented portrait SPI display. This is a bench candidate. Keep a recovery path and use a trusted network. The image runs Active network tests at startup, provides a root serial console and ships without an SSH key. Adding an Ed25519 public key as `ssh.pub` grants the corresponding key holder passwordless sudo as `gull`. Keep the card under your control.

## Check and try the card

1. Check `sha256sum -c SHA256SUMS` in the artifact directory. Verify the checksum file through a trusted channel. It is unsigned.
2. Decompress the `.img.xz` with `xz -dk` and write the whole image to a spare microSD card of at least 256 MiB. Imaging erases the target card. Check the target carefully. Do not write this image to NAND.
3. With power off, insert the card. Check the displayed version and first eight revision characters against `RELEASE`. Expect SD as the boot source. To return to NAND, power off and remove the card.
4. To change mode, edit `ethergull.ini` on the FAT32 partition before boot. See README.md in the source archive for wiring, port selection and limitations.

## Build and inspect

Unpack the source tarball. Install the host prerequisites in README.md. Run `scripts/build-lume.sh` and `scripts/test-lume.sh` from the extracted directory. The RELEASE file preserves the display ID. The build downloads the pinned toolchain and dependencies. Build times, certificate selections and filesystem identifiers can change the resulting bytes.

For a new candidate, from a clean Git checkout run `scripts/release-lume.sh 0.1.0-rc1`. It builds the committed revision, tests it and creates a local artifacts directory. It does not flash, tag or publish. Use a fresh directory for every candidate. The third-party archive includes the Linux and Buildroot sources, the target packages below, toolchain information and the selected root certificates. The source archive supplies patches, configurations and build scripts.

## Component notices

- EtherGull, including the GPL loader and splash, uses GPL-2.0-only except as marked. Linux 6.18.71 includes its COPYING and LICENSES files.
- Buildroot 2026.11 supplies BusyBox 1.38.0, ethtool 7.2, iproute2 7.3.0, libgpiod 1.6.5 and libpcap 1.11.0. Package metadata and patches are under Buildroot's package directory.
- The Bootlin ARMv7 hard-float 2026.08-1 toolchain provides musl 1.2.6. See the toolchain summary and musl COPYRIGHT in the notices.
- Dropbear 2026.94, sudo 1.9.17p2, curl 8.23.0 and Mbed TLS 3.6.7 are cross-built separately. Their upstream archives contain the full licensing terms. Debian's ca-certificates supplies the Mozilla roots.

An actual card boot, configuration checks and extended stability testing are required before calling this a tested release. Factory restoration and interrupted NAND updates remain experimental.
