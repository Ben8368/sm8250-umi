# Boot architecture

## Qualcomm SM8250 / Xiaomi Umi chain

The vendor XBL and ABL load an Android Boot v2 envelope. In the [firmware path](umi-uboot-boot.md), the payload is U-Boot with the Umi board configuration. U-Boot can load EFI applications and pass a working device tree to an OS loader. The [board handoff metadata](../../boot/chains/qualcomm/sm8250/umi.yaml) also records the frozen direct Linux path for reproducing existing images.

The U-Boot wrapper uses the pinned [ABL baseline inputs](source-locks.md) and validates the DTBO against the packaged device tree. Device description and memory-map checks belong to the [board hardware layer](../../devices/xiaomi/umi/hardware/README.md). The vendor ROM, XBL and ABL are provided by the device.

## Installer handoff

The official installer must boot from its original ARM64 EFI entry and receive the working Umi DTB. After EFI boot services exit, the installer kernel must discover the installation media and target disk with its own drivers. The installed system has a separate kernel and must pass its own storage, restart and OTA checks. The [migration plan](../implementation-plan.md#固件迁移) records these gates.
