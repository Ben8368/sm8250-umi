# Boot architecture

## Qualcomm SM8250 / Xiaomi Umi chain

The [board handoff metadata](../../boot/chains/qualcomm/sm8250/umi.yaml) describes the paths without making them interchangeable. The pre-existing vendor chain includes XBL and ABL. The maintained native path is **ABL → Android Boot v2 envelope → Linux + initramfs + Umi DTB**, subject to the stock DTBO handoff and the board's validated load layout. `tools/build/boot.sh` only packs; the fnOS adapter prepares its early userspace and UUID. The ROM/XBL/ABL are not built or flashed by this repository.

**Experimental alternate path:** ABL → diagnostic Android envelope → BootShim + EDK2 firmware volume → EFI application. The local `umiLinux` profile filters Darwin/UniXNU, retains GOP and publishes FDT diagnostics. [Linux EFI RAM boot](../xiaomi-umi/evidence/uefi-linux-73-20261223/device.md) and [GPT-verified RAM handoff](../xiaomi-umi/evidence/uefi-gpt-mirror-20261224.md) cover specific hardware runs. [Physical ESP handoff](../xiaomi-umi/evidence/uefi-esp-handoff-20261224.md) has host-side evidence; physical ESP boot and persistent installation remain unverified.

## Future handoffs (planned)

The [Umi U-Boot diagnostic](../../boot/loaders/u-boot/README.md) has [physical UFS and Btrfs read evidence](../xiaomi-umi/evidence/uboot-btrfs-v6-20261225.md). A [fixed-configuration experiment](../xiaomi-umi/evidence/uboot-efi-persistent-20261225.md) also booted Linux through EFI from the Boot partition. The [Umi U-Boot design](umi-uboot-boot.md) describes the intended XBL → ABL → Boot U-Boot → Btrfs → Linux EFI Stub chain. File updates, multiple-kernel management and automatic rollback remain planned. The [shared board description](../../devices/xiaomi/umi/hardware/README.md#u-boot-接口预留) defines the DTB validation entry point.

FIT is a payload container and extlinux is a boot configuration format; they are not firmware. EDK2 provides UEFI firmware, GRUB is a distinct EFI boot manager, and Linux EFI Stub is the kernel's EFI entry. An eventual EFI or FIT formatter can live in `boot/formats/` only when it has an implementation and a test. Distributions select a tested chain explicitly; they do not own firmware policy.
