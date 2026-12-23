# SM8250-UMI

Independent mobile Linux board support for the **Xiaomi Mi 10 (Umi)** and its **Qualcomm Snapdragon 865 (SM8250)**. A community project, not affiliated with or endorsed by Xiaomi, Qualcomm, or fnOS. [简体中文](README.zh-CN.md)

| Area | Summary |
| --- | --- |
| Linux Stable 6.18.y with Xiaomi ABL (Android Boot v2) | Verified only for scoped hardware and historical builds; every new build needs its own acceptance <!-- fact: abl-linux-boot=verified-scoped --> |
| fnOS ARM64 | Native Btrfs image is built only from the locked ARM64 UEFI ISO `trimfs.tgz` userland; Umi results remain limited to the cited build and checks <!-- fact: fnos-native-image=verified-scoped --> |
| EDK2 / UEFI | Experimental diagnostics <!-- fact: edk2-diagnostics=experimental -->. Experimental EFI boot reached Linux probe PID 1 on Umi CSOT from RAM FAT. Booting fnOS through EFI remains untested <!-- fact: uefi-linux-boot=experimental --> |
| U-Boot | Planned, not integrated <!-- fact: uboot-native=planned --> |
| Debian / Ubuntu | No separate images; fnOS ARM64 is the Debian path <!-- fact: debian-ubuntu=unsupported --> |

Current status, evidence levels and boundaries live in one place each: the [capability table](docs/xiaomi-umi/capabilities.md), the [project context](docs/CONTEXT.md) and [quality rules](docs/QUALITY.md). This README does not track build or release state.

No release has been published from this repository <!-- fact: release-current-repo=none -->. Earlier repositories' historical releases are in the [release guide](docs/xiaomi-umi/release.md).

## Build on a Linux host

```bash
./tools/device/info.sh
./tools/build/kernel.sh query auto
./tools/build/boot.sh --help
./tools/build/uefi.sh --help
./tools/build/image.sh native --help
```

Follow the [build guide](docs/xiaomi-umi/build.md) and the [EDK2 guide](boot/loaders/edk2/README.md). Builds are offline and never touch a device. Read the [device acceptance policy](docs/device-acceptance.md) before any hardware operation; flashing needs explicit authorization.

[Documentation index](docs/README.md) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [License and attribution](NOTICE.md)
