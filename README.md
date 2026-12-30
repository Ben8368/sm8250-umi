# SM8250-UMI

U-Boot firmware project for **Xiaomi Mi 10 (Umi)** / **Snapdragon 865 (SM8250)**. Independent of Xiaomi, Qualcomm and fnOS. [简体中文](README.zh-CN.md)

The [firmware roadmap](docs/implementation-plan.md#固件迁移) includes booting and installing the official fnOS ARM64 ISO. <!-- fact: fnos-official-iso=planned -->

## Capability matrix

| Area | Verified in tested builds | Implemented, validation pending | Experimental | Unsupported or retired |
| --- | --- | --- | --- | --- |
| Boot | ABL / Android Boot v2 <!-- fact: abl-linux-boot=verified-scoped --> | — | U-Boot Btrfs/EFI <!-- fact: uboot-native=experimental --> | — |
| Kernel and OS | Native fnOS ARM64 Btrfs (ISO userland) <!-- fact: fnos-native-image=verified-scoped --> | Frozen Linux 6.18.y build, UFS AH8 / MGLRU / scheduler tuning | Frozen Linux 7.3.y, official fnOS kernel + Umi drivers, fnOS OTA¹ | Standalone Debian/Ubuntu <!-- fact: debian-ubuntu=unsupported --> (early Debian port retired) |
| Display and media | CSOT 90 Hz, Adreno 650 Turnip, Iris H.264 | ST FTS touch, internal speakers/mics | Qualcomm VA-API, Venus | SMS panel; CSOT 60 Hz retired |
| I/O and network | USB NCM/ACM | USB Host switching, QCA6390 Wi-Fi/Bluetooth, SDX55M LTE/NR | NFC | Camera, fingerprint, infrared |
| Power | Basic charging and fixed USB PD | Charge limit, wired PPS | Wireless charging | Suspend/deep standby |
| NAS services | Samba daemon | WebDAV/FTPS | Docker | — |

¹ A fresh fnOS 1.2.1011/c1193 install updated through WebUI to 1.2.1202/c1275 and confirmed its new slot on the first automatic reboot. With a non-empty ZFS volume only temporarily mounted by a provisional service, the first-round update also confirmed c1275; automatic cutover on a natively registered volume remains pending.

[Evidence and test boundaries](docs/xiaomi-umi/capabilities.md) · [Project context](docs/CONTEXT.md)

No public release yet. <!-- fact: release-current-repo=none --> [Release and flashing guide](docs/xiaomi-umi/release.md)

[U-Boot build](boot/loaders/u-boot/README.md#构建) · [Legacy Linux build](docs/xiaomi-umi/build.md) · [Documentation](docs/README.md) · [Contributing](CONTRIBUTING.md) · [Attribution](NOTICE.md)
