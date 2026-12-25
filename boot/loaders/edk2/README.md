# Xiaomi Umi UEFI (experimental)

This directory builds Linux-only diagnostic UEFI firmware for Xiaomi Mi 10 (Umi). Its Android Boot wrappers are for temporary Fastboot tests. The supported fnOS installation continues to use the separate ABL Android Boot v2 workflow.

For USB recovery of the FDT audit without photographing the pages, see [Umi USB replay](usb-replay.md).

## Locked source

`source-lock.json` fixes `reAAAq/uefi-umi` at `48bc41218c480519bfd299c22205f44e418df9d0` and every checked-out submodule. Run `./fetch-source.sh /path/to/uefi-umi` to clone that exact tree. The source retains its BSD-2-Clause-Patent license and copyright notices; it is fetched as a dependency rather than copied into this repository.

## Linux-only port boundary

The referenced upstream Umi profile is paired with UniXNU and includes `UniXNUPkg` and `DarwinBootPkg`. This project must not build, bundle, or redistribute XNU, IPSW, Apple-only binaries, or Darwin boot components. The upstream Umi package also describes a read-only RAM FAT payload; that is useful for early diagnostics but does not provide persistent UFS storage, GPT discovery, or a tested Linux EFI handoff. Do not reuse its Darwin memory labels or assumptions as a Linux memory map.

The build entry point prepares the `umiLinux` profile. It filters DarwinBoot and UniXNU references from DSC, FDF and APRIORI, retains the upstream Umi GOP, key and RAM payload drivers, and builds the memory-map app and both read-only and relay variants of the FDT audit. Only the memory-map app is included in the FV; the FDT audit is a standalone RAM FAT app. It reuses a generated profile only when the inputs and every generated file still match its manifest. Fetch a fresh clone for a changed or older overlay.

## Build and audit locally

Use Linux x86_64 or aarch64 with Python 3.11 or later. On Ubuntu 24.04 or WSL2, place the disposable UEFI clone on the Linux filesystem. Run the following from the SM8250-UMI checkout.

```sh
uefi_tools="$PWD/boot/loaders/edk2"
source_dir="$HOME/uefi-umi-source"
sudo apt-get update
sudo apt-get install -y python3-venv dosfstools mtools
python3 -m venv "$HOME/umi-uefi-venv"
source "$HOME/umi-uefi-venv/bin/activate"
"$uefi_tools/fetch-source.sh" "$source_dir"
(cd "$source_dir" && ./setup_env.sh -p apt)
"$uefi_tools/build-linux-ram-experiment.sh" "$source_dir" "$HOME/umi-uefi-attempt-01"
python3 "$uefi_tools/package-ram-experiment.py" "$HOME/umi-uefi-attempt-01" --verify-only
(cd "$HOME/umi-uefi-attempt-01" && sha256sum -c SHA256SUMS)
```

The output directory must be new. If omitted, the script creates a fresh `umiLinux-run.*` directory under the UEFI source clone. Each build retains the compiler log, packaging audit, source and patch digests, overlay manifest, FD, BootShim, DTB, FAT image and `SHA256SUMS`. The payload contains firmware only, so Linux kernel SHA, kernel package, fnOS and OTA results belong to later tests.

## Wrapper comparison

All four images contain byte-identical BootShim, firmware, CSOT DTB and 8 MiB FAT16 ramdisk inputs. The FAT volume label is `UMIDIAG` and `README.TXT` provides a file to look for from the EFI Shell once the RAM disk is mapped. The wrapper audit verifies page alignment, header load addresses, the Android image ID and the exact section bytes, including the decompressed BootShim and firmware.

| Image suffix | Page size | Kernel / ramdisk / DTB header address | DTB placement |
| --- | ---: | --- | --- |
| `v1-2048` | 2048 | `0x10008000` / `0x11000000` / absent | After the gzip stream, inside the kernel section |
| `v2-2048` | 2048 | `0x10008000` / `0x11000000` / `0x11f00000` | Separate section |
| `v2-4096-upstream-addresses` | 4096 | `0x10008000` / `0x11000000` / `0x11f00000` | Separate section |
| `v2-4096-abl-addresses` | 4096 | `0x00008000` / `0x01000000` / `0x01f00000` | Separate section |

Compare the two 4096 v2 images to isolate the header address base, and the two v2 images with upstream addresses to isolate page size. The two 2048 images isolate the v1/v2 wrapper and its DTB placement. The ABL addresses come from the existing qualified Linux wrapper. These are header fields. The firmware's actual entry DTB and initrd locations are established by ABL on the device. The v1 image follows the upstream wrapper shape using the FnNAS Linux-only firmware and CSOT DTB. [Pinned upstream Umi experiment log](https://github.com/reAAAq/uefi-umi/blob/48bc41218c480519bfd299c22205f44e418df9d0/Platforms/Xiaomi/umiPkg/README.md)

## Headless entry probes (no EDK2 execution)

Use the **archived 2026-12-04 v2/4096 ABL control directory**, not a similar rebuild. This optional experiment extracts the probe and packer from pinned Git objects, patches a disposable copy, and checks `/psci/method` in the pinned DTB. It preserves the complete 64-byte ARM64 entry header, shim length, FD, FAT and DTB. Only the shim body changes in the decompressed payload. Neither probe touches the framebuffer, writes a ramoops marker, copies the FD, nor starts SEC. Each waits on the architectural timer and requests a PSCI reset through SMC; if reset returns it parks. The unusual upstream `text_offset` is deliberately unchanged, not validated as an ABL runtime address.

```sh
# Linux with clang, LLVM tools, patch, device-tree-compiler; QEMU test is optional.
control=/mnt/d/fnnas-evidence-archive/uefi-wrapper-build-20261204
probes="$HOME/umi-entry-probes-01"    # must not already exist
bash "$uefi_tools/build-entry-probes.sh" "$source_dir" "$control" "$probes"
python3 "$uefi_tools/package-ram-experiment.py" "$control" --entry-probe-dir "$probes" --verify-only
(cd "$probes" && sha256sum -c SHA256SUMS)
python3 "$uefi_tools/test-entry-probes-qemu.py" "$probes"
```

QEMU starts at the first instruction of the decompressed image, **after** the untested ABL handoff. See [host results and hashes](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md). For an authorized temporary hardware test, start with the 3 s image, on one identified, unlocked `product=umi`, `is-userspace=no` device. Capture timestamped USB disconnect/re-enumeration, physical restart and post-reboot system identity. Do not press keys or send a host reboot during the observation window. Verify recovery before independently testing the 9 s image. A reproducible ~6 s shift between the two is more informative than a single reboot; fixed-delay reboots, a black screen, `OKAY`, or a missing pstore marker alone are inconclusive. No flash, partition change or persistent installation is part of this test.

### Isolate the ARM64 entry offset

The same handset reached Linux diagnostic PID 1 with an archived RAM control whose Image header has `text_offset=0`. To compare against the previously tested 3 s entry probe without changing the FD destination, make a separate artifact. This mode checks the physical-reference image and its inputs, then changes only bytes 8–15 of the decompressed header. It is not a production firmware change.

```sh
mkdir "$HOME/umi-offset0"
python3 "$uefi_tools/package-ram-experiment.py" "$control" --entry-probe-dir "$probes" \
    --zero-offset-dir "$HOME/umi-offset0" --mkbootimg "$probes/mkbootimg.py"
python3 "$uefi_tools/package-ram-experiment.py" "$control" --entry-probe-dir "$probes" \
    --zero-offset-dir "$HOME/umi-offset0" --verify-only
```

Start each device run in a freshly entered bootloader, including the original 3 s control. Do not interpret repeated `fastboot boot` commands in a left-over session as independent trials. Keep RAM-probe PID 1, timed reset, and EDK2 handoff as separate evidence.

### Isolate the DTB used by ABL

`package-dtb-control.py PROBE LINUX_CONTROL NEW_IMAGE` replaces only the separate Android v2 DTB section and its dependent size, padding and image ID. Inputs must match the pinned 3 s/9 s reset probes and the previously booted CSOT Linux RAM image. The compressed kernel bytes (including shim and inert FD), header addresses and FAT are copied unchanged. Repeat with `--verify-only` to compare the complete output. This is a RAM diagnostic, not a change to the installed DTBO or a general firmware DTB substitution. Use the project's overlay preflight before a hardware test. Explicit `--firmware` accepts only the archived full-FD ABL-address wrapper instead of a reset probe; static verification is not evidence of FD execution. See the [dated evidence record](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md).

## Device evidence

The [2026-12-04 Umi comparison](../../../docs/xiaomi-umi/evidence/uefi-wrapper-20261204/README.md) records the device results and the SHA-256 of each tested image. With the Linux-control DTB the full FD subsequently reached the photographed Project Silicium splash and boot manager failure screen. See the [physical evidence](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md).

On a Umi already in bootloader Fastboot, record `fastboot getvar product`, `unlocked` and `is-userspace` before each temporary test. Use `fastboot boot <image>` for one image at a time. Record the image SHA-256, whether Fastboot disconnects, the screen state, key response and which progress markers survive in pstore after a warm reboot. Read `/sys/fs/pstore/` from the recovered system with an account that can access it. A Fastboot `OKAY` records the command acknowledgement. Confirm takeover using on-device output.

| Last observed evidence | Next stage to inspect |
| --- | --- |
| ABL Fastboot still answering, with no new UEFI trace | Wrapper and ABL handoff, and whether pstore retained the attempt |
| `UMI0` | BootShim FD copy |
| `UMI1` | Jump to the FD and SEC |
| SEC or PEI | MMU, HOB and DXE transition |
| DXE with a black screen | GOP, console and display |
| RAM FAT default EFI application | `GetMemoryMap()` captured on device; audit ranges and test return/key handling |

The inherited memory descriptors are specific to the upstream test setup. Compare the actual Umi memory size, FDT/SMEM ranges, reserved memory and EFI memory map before testing Linux EFI Stub and `ExitBootServices`.

The full FD with the Linux-control DTB reached `PlatformBootManagerUnableToBoot()`. The original UMIDIAG FAT only contains `README.TXT`; the diagnostic app compiled into FV does not automatically establish a BDS boot path. The RAM FAT candidate adds `\EFI\BOOT\BOOTAA64.EFI` (the matching `LinuxMemoryMapDiag` application, SHA-256 `31f6616e6008cf593939fc5c2a013fbd1e20a607039358ae7ebd46fa777ba964`). On 2026-12-04, the device executed it and displayed `UEFI_MEMORY_MAP version=1 descriptor_size=48 bytes=3024`, 63 descriptors, and the final `Map captured before Linux handoff` prompt. This verifies EFI application execution and a successful `GetMemoryMap()` call; the source volume is inferred from the controlled FAT change. It does not verify a physical key press, validate the inherited descriptor ranges against live Umi reservations, or exercise `ExitBootServices()`, Linux EFI Stub, Linux, fnOS or OTA. The exact loaded device path was not printed. See the [dated evidence record](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md).

For host-only Linux handoff preparation, run `python3 stage-linux-efi.py KNOWN_GOOD_RAM_PROBE NEW_DIRECTORY` with mtools and dosfstools. This verifies the archived EFI kernel and stages an 80 MiB non-autoboot FAT. It is not a Fastboot image.

### Linux EFI on QEMU virt

Run `python3 capture-linux-efi-qemu.py STAGE_FAT QEMU_EFI_FD NEW_EVIDENCE_DIR` on Linux. This local experiment extracts and verifies the archived CSOT90 kernel and initramfs. QEMU supplies the two files separately with `-kernel` and `-initrd`, and virt firmware supplies its own FDT. This does not exercise the Umi RAM FAT driver, ABL or the handset FD.

The archived kernel lacks PL011 console support. The test uses ramfb and captures changed frames once per second. Inspect the PPM files for EFI framebuffer initialization, `Run /umi-probe as init process`, the matching PID 1 version and mount results. A successful capture or an EFI exit message alone cannot prove kernel takeover. Missing Umi peripherals on virt are expected. See the [dated run](../../../docs/xiaomi-umi/evidence/uefi-fastrpc-v4-20261223/README.md).

### RAM2 from a read-only FAT

For a new candidate, build the [generic CSOT kernel](../../../docs/xiaomi-umi/build.md#umi-内核入口) with `auto`. Pass its evidence directory and the locked Ubuntu ARM64 `busybox-static` package to a fresh pinned EDK2 checkout. Obtain the package through Ubuntu Noble’s signed ARM64 APT index. The packer verifies the package SHA-256 before extraction.

```sh
# From the repository root on Linux
UMI_KERNEL_VERSION=auto bash tools/build/ci-build.sh generic "$KERNEL_WORK"
EVIDENCE="$KERNEL_WORK/evidence"
apt-get download busybox-static:arm64=1:1.36.1-6ubuntu3.1
# Set BUSYBOX_DEB to the downloaded .deb. Use new destinations.
UMI_EFI_KERNEL_EVIDENCE="$EVIDENCE" UMI_EFI_BUSYBOX_DEB="$BUSYBOX_DEB" \
  bash tools/build/uefi.sh "$PINNED_UEFI_SOURCE" "$BUILD"
uefi=boot/loaders/edk2
args=(--kernel-evidence "$EVIDENCE" --busybox-deb "$BUSYBOX_DEB")
python3 "$uefi/package-linux-efi.py" "$BUILD" virt.fat --virt "${args[@]}"
python3 "$uefi/capture-linux-efi-qemu.py" --fat --outer virt.fat "$QEMU_EFI_FD" graphics
python3 "$uefi/package-linux-efi.py" "$BUILD" Umi-Linux-EFI-73.img --umi "$V4" "${args[@]}"
python3 "$uefi/package-linux-efi.py" "$BUILD" Umi-Linux-EFI-73.img --umi "$V4" "${args[@]}" --verify-only
```

Set V4 to the [handset-tested v4 recorder](../../../docs/xiaomi-umi/evidence/uefi-fastrpc-v4-20261223/README.md). The new candidate changes the EFI app, Linux Image and RAM initramfs in the wrapper FAT. The recorder supplies the existing BootShim, FD and CSOT DTB. The packer checks the Image against the build evidence and matches the launcher against the Image and initramfs digests. The RAM probe uses the pinned static BusyBox and built-in kernel drivers.

The default generic probe uses `efi=debug,noruntime`. The USB report includes the final EFI descriptors, the FDT map size and descriptor size, the live FDT `/reserved-memory` tuples, and `/proc/iomem` between `UMI_EFI_MEMORY_BEGIN` and `UMI_EFI_MEMORY_END`. Match the descriptor count to map size divided by descriptor size before comparing against the fixed FDT reservations.

#### Test EFI runtime shutdown

Set `UMI_EFI_RUNTIME_RESET=1` and `UMI_EFI_RUNTIME_SHUTDOWN=1` with the
generic kernel evidence and pinned BusyBox inputs. Pass `--runtime-reset
--runtime-shutdown` to both packaging and readback. The probe requests poweroff
after 35 seconds only when the EFI and fallback trace probes can be armed.
Use `verify-runtime-shutdown.py LOG` on the QEMU serial log or recovered
ramoops console. It requires EFI reset type 2 and rejects the PSCI fallback.
Physical power state must be observed separately. A successful test powers the
handset off and requires a physical power-on to recover. Never flash this probe.

#### Boot the native fnOS initramfs through EFI

Set `UMI_EFI_FNOS_BOOT`, `UMI_EFI_FNOS_SHA256`, and `UMI_EFI_FNOS_ROOT_UUID`
with `UMI_EFI_RUNTIME_RESET=1` for the build. Pass `--fnos-boot`,
`--fnos-boot-sha256`, `--fnos-root-uuid`, and `--runtime-reset` to packaging
and readback. The input is a locally built native Android v2 boot image. Its
kernel and initramfs are extracted without modifying the initramfs. The Btrfs
UUID in the boot command line must match the supplied target UUID.
The default launcher accepts the read-only Umi RAM device. Booting the real
root requires an authorized temporary boot and compatible kernel modules.
No fnOS userland is distributed with the repository.

#### Boot-contained fnOS candidate

The experimental host packer can place EDK2, the EFI kernel and initramfs
in one Android v2 Boot image. It uses the existing Boot partition and a
read-only 80 MiB RAM FAT. No physical ESP or GPT change is needed.
The firmware build must match the exact native Boot input and root UUID.
Build without the UFS handoff adapter, SMMU survey or ESP selector.
The following Linux commands assume a fresh, pinned UEFI source clone and
an already built native fnOS Boot image. Set the input variables to the
verified artifacts and their recorded values.

```bash
UMI_EFI_RUNTIME_RESET=1 \
UMI_EFI_FNOS_BOOT="$FNOS_BOOT" \
UMI_EFI_FNOS_SHA256="$FNOS_BOOT_SHA256" \
UMI_EFI_FNOS_ROOT_UUID="$FNOS_ROOT_UUID" \
  boot/loaders/edk2/build-linux-ram-experiment.sh "$NEW_UEFI_SOURCE" "$NEW_BUILD"

args=("$NEW_BUILD" "$NEW_CANDIDATE"
      --fnos-boot "$FNOS_BOOT" --fnos-boot-sha256 "$FNOS_BOOT_SHA256"
      --fnos-root-uuid "$FNOS_ROOT_UUID" --boot-capacity-mib 128
      --dtbo "$DTBO_IMAGE")
python3 boot/loaders/edk2/package-fnos-boot.py "${args[@]}"
python3 boot/loaders/edk2/package-fnos-boot.py "${args[@]}" --verify-only
```

Set the capacity to the intended Boot partition size. The 128 MiB example
is the size recorded for the reference device. The output directory contains
`boot.img`, `manifest.json` and `SHA256SUMS`. The packer checks firmware
build identities, payload bytes, FAT readback, Android section layout and
capacity. The outer boot DTB is taken from the verified native Boot image,
so it can carry the Umi DTBO symbols. The upstream firmware DTB remains
checked against its build lock. Both packaging and readback require the installed
or intended DTBO image. The packer runs `check-installed-dtbo.py` against all
entries and the exact outer DTB with `--protect-live`, and records the DTBO and
checker digests in the manifest. Use the DTBO matching the intended device.
The host needs `dtc`, `fdtget`, `fdtput` and `fdtoverlay` in addition to the FAT
tools. The hashes provide integrity checks, not a signature.

For a kernel update, first build the native Boot image with the matching
kernel, initramfs and root UUID, then build fresh matching EDK2 firmware and
package the pair. The EFI launcher binds the payload and command line at
firmware build time. The current OTA tooling does not automatically install
these candidates. Boot-only installation, cold boot, recovery and an
authorized OTA commit need separate validation. Existing RAM probes and
their wrappers remain temporary experiments.

For the experimental ESP launcher, set `UMI_EFI_FNOS_ESP_UUID` at build time and
pass the same `--fnos-esp-uuid` to packaging. `package-fnos-esp.py` creates a new
local GPT disk image with a FAT32 ESP and verifies its contents. The launcher
requires the matching GPT partition signature. Use `--virt` for the QEMU
launcher. With an ESP UUID, the firmware registers a **Umi fnOS (UFS)** boot
option in its firmware volume. It connects available drivers and selects exactly
one GPT system partition with the specified UUID and a UFS device path. Missing
or ambiguous matches are refused. The experimental Umi UFS adapter can adopt
an already active link under the explicit DMA contract described below. Persistent
installation and OTA kernel selection remain unverified. The RAM image must not
be flashed as an installation image.

With the UFS handoff adapter enabled, build the two halves from the same
firmware directory. The build records the versioned pre-start quiesce
capability against the FD, launcher and overlay manifest in
`physical-esp-capability.json`. Packaging and verification require this
record and reject older launchers or mixed firmware outputs. Rebuild older
directories with the current build script. The record checks build integrity
and is not a signature. Use a test partition UUID for local files. The Umi
firmware volume supplies the launcher, so the RAM FAT is empty and the
file-only GPT fixture contains just `LINUX.EFI` and `INITRD.GZ` on its ESP.
This keeps a RAM copy or the removable-media fallback from satisfying the
physical probe. The QEMU fixture still needs its own fallback application.

```bash
native=(--fnos-boot "$UMI_EFI_FNOS_BOOT" --fnos-boot-sha256 "$UMI_EFI_FNOS_SHA256"
        --fnos-root-uuid "$UMI_EFI_FNOS_ROOT_UUID" --fnos-esp-uuid "$UMI_EFI_FNOS_ESP_UUID")
python3 package-fnos-esp.py "$BUILD" ufs-4kn.gpt "${native[@]}" --sector-size 4096
python3 package-fnos-esp.py "$BUILD" ufs-4kn.gpt "${native[@]}" --sector-size 4096 --verify-only
python3 package-linux-efi.py "$BUILD" umi-esp-ram.img --umi "$V4" --runtime-reset "${native[@]}"
python3 package-linux-efi.py "$BUILD" umi-esp-ram.img --umi "$V4" --runtime-reset "${native[@]}" --verify-only
```

The [host record](../../../docs/xiaomi-umi/evidence/uefi-esp-handoff-20261224.md)
covers the original 512-byte experiment. The file-only GPT defaults to 512-byte
sectors (80 MiB ESP, LBA 2048). The 4096-byte profile starts at LBA 256
and uses a 260 MiB FAT32 ESP so that one sector per cluster still gives
at least 65525 data clusters. Both start at 1 MiB. The Android RAM FAT
has its own fixed geometry. Keep the sector size alongside the raw image
and use the same selector and inputs for readback. The verifier checks both
GPT copies, extracts the ESP to a temporary file, checks the primary and
backup boot sectors and compares the files with the selected payload.

For QEMU, add `--virt` to both GPT commands and set the virtio-blk device
properties `logical_block_size=4096,physical_block_size=4096` with the
read-only drive. Inspect a file with `fdisk -b 4096 -l ufs-4kn.gpt`.
The [4Kn host record](../../../docs/xiaomi-umi/evidence/uefi-esp-4kn-20261224.md)
covers file images only. A handset experiment needs a matching existing UFS ESP, the
platform DMA contract below and separate authorization. Capture the selected
partition, payload identity, controller stop and routing result before
`StartImage`, then the EFI stub and root mount from the same boot.

#### Test EFI runtime reset

Set `UMI_EFI_RUNTIME_RESET=1` for the generic firmware build and pass `--runtime-reset` to each packaging and readback command above. The Umi wrapper keeps the recorder's BootShim and DTB and takes the new FD from the build's `SHA256SUMS`. The generated profile binds `UmiRuntimeResetLib` to `ResetSystemRuntimeDxe`. At ReadyToBoot it publishes seven 4 KiB MMIO pages for the reset path, including the two SPMI channel-map pages and the primary PON read and write channels. With an identity map the library uses the published physical addresses. At a virtual-address-change event it converts each page independently. A failed publication or conversion leaves runtime access disabled in this library.

The probe boots with `efi=debug tp_printk` and logs whether it armed `umi_efi_reset` and `umi_restart_fallback`. On Umi, capture the final EFI descriptors over ACM and recover the corresponding ramoops console after reboot. Check that the reset probe fired and that the native fallback did not run. If EFI reports a fault, retain the first faulting instruction and address when available. QEMU virt can exercise the Linux probes using its own firmware.

#### Prepare a warm reset probe

For a separate warm candidate, add `UMI_EFI_RUNTIME_WARM=1` alongside
`UMI_EFI_RUNTIME_RESET=1` during the firmware build. Pass both
`--runtime-reset --runtime-warm` to each `package-linux-efi.py` invocation.
Use a fresh source clone and new output paths. The build manifest and payload
identity bind the selected probe to the launcher.

The RAM probe sets `/sys/kernel/reboot/mode` to `warm` and checks it back
before requesting a restart. It also records the EFI reset type from AArch64
register x0. If the reboot mode or required tracing cannot be set, the probe
stays in RAM. If the restart returns, it records the failure and does not
trigger a forced reset. The expected EFI type is 1. Recover the matching
ramoops console and check for the type, the absence of the Linux fallback,
and the device returning to the installed system. A warm request alone does
not establish the physical reset behavior.

Run `python3 -B boot/loaders/edk2/test-runtime-warm.py` on Linux for the
probe generation and guard tests. Check a captured QEMU serial log or recovered
ramoops console with `python3 -B boot/loaders/edk2/verify-runtime-warm.py LOG`.
The checker covers the recorded request and EFI entry, with no recorded Linux
fallback. Confirm the physical outcome separately. This candidate requires separate device
authorization for a temporary Fastboot boot. EFI shutdown is covered separately
in the [Umi shutdown and fnOS run](../../../docs/xiaomi-umi/evidence/uefi-power-fnos-20261223.md).
The [host run](../../../docs/xiaomi-umi/evidence/uefi-runtime-warm-20261223/host.md)
records the QEMU result. The [Umi run](../../../docs/xiaomi-umi/evidence/uefi-runtime-warm-20261223/reset.md)
recorded EFI type 1 and returned to the installed system.

#### Replay the archived RAM2 inputs

Use the archived CSOT90 stage.fat and the [v4 recorder](../../../docs/xiaomi-umi/evidence/uefi-fastrpc-v4-20261223/README.md) with a fresh umiLinux build. From this directory on Linux, set BUILD to the DEBUG_CLANGPDB directory and use new output names.

```sh
python3 package-linux-efi.py "$STAGE" "$BUILD" virt.fat --virt
python3 package-linux-efi.py "$STAGE" "$BUILD" virt.fat --virt --verify-only
python3 capture-linux-efi-qemu.py --fat --outer virt.fat "$QEMU_EFI_FD" graphics
python3 package-linux-efi.py "$STAGE" "$BUILD" Umi-Linux-EFI-RAM2.img --umi "$V4"
python3 package-linux-efi.py "$STAGE" "$BUILD" Umi-Linux-EFI-RAM2.img --umi "$V4" --verify-only
```

The virt fixture requires the virt FDT. Check the serial log for LoadFile2 delivery and inspect the frames for /umi-efi, PID 1 and the EFI_RAM2 flags. The two applications share the file reader, LoadImage and Linux initrd provider. The host checks SHA-256 and the launcher checks size and CRC32 for accidental changes.

The temporary Android v2 wrapper keeps the tested BootShim, FD and CSOT DTB. The 80 MiB FAT requires moving the header DTB address to 0x06100000. The Umi application requires the read-only Umi RAM device and repeats the v4 audit after LoadImage. It stops on unexpected RAM geometry, FDT, reservation or board checks. The stub owns ExitBootServices and can change the memory map after that audit.

RAM2 removes the ABL initrd bounds from a copy of the audited FDT before StartImage. The --outer fixture also loads the 80 MiB disk into virt RAM and points /chosen at it to reproduce the original failure. Check for EFI_RAM2 pid=1 and outer=no. The probe uses efi=noruntime to isolate the runtime fault seen during RAM1 reboot.

When StartImage returns, the launcher enumerates live loaded images to release a kernel retained after a pre-entry failure. It restores the original FDT before removing LoadFile2. A failed FDT restoration or cleanup stops the launcher in place. Run `python3 -B boot/loaders/edk2/test-linux-boot.py "$PINNED_UEFI_SOURCE"` from the repository root to exercise the production cleanup paths with synthetic boot services.

Use a separately authorized Fastboot RAM boot with USB ACM capture already running. The probe schedules a reboot about 35 seconds after PID 1 starts. If ACM never appears, preserve the last screen and the next boot's archived console-ramoops-0 before rebooting again.

## Runtime FDT audit (diagnostic only)

Build the `umiLinux` profile above to obtain `AARCH64/LinuxFdtDiag.efi`. Use the **physically observed RAM diagnostic image** (`dd4aebb1…`), not the full-FD image without the fallback app and not the Linux staging FAT:

```sh
python3 "$uefi_tools/package-ram-diag.py" --fdt-audit \
    TESTED_RAMDIAG_IMG "$source_dir/Build/umiLinuxPkg/DEBUG_CLANGPDB" NEW_FDT_AUDIT_IMG
```

The packer checks the base SHA-256, reads the replacement app and `README.TXT` back from the FAT, runs `fsck.fat -n`, and rejects changes outside the FAT and Android image ID. The new build's FD is **not** used. This is a temporary diagnostic wrapper, not an install image. It does not publish or edit an FDT, start Linux, or call `ExitBootServices()`.

For an optional host smoke test, run `python3 test-fdt-diag-qemu.py APP QEMU_EFI_FD SERIAL_LOG` with QEMU AArch64, dtc, dosfstools and mtools. The synthetic fixture checks EFI table parsing and reservation accounting. Run `python3 test-fdt-diag-qemu.py --landscape APP QEMU_EFI_FD CAPTURE_DIR` to exercise the 1080×2340 VirtIO GOP path and capture the first three pages. This mode uses synthetic FDT ranges and virtual key input.

The EDK2 workflow runs `test-diagnostics-qemu.sh BUILT_EDK2_TREE QEMU_EFI_FD NEW_EVIDENCE_DIR` after the firmware build. It checks the FDT diagnostic, relay refusal without safe Umi ranges, and landscape GOP pagination, and records hashes and serial logs. It boots the standalone apps with QEMU's own `virt` firmware, **not** the Umi firmware, ABL, or Linux EFI Stub. The local evidence directory also retains synthetic GOP captures; Actions uploads only logs and digests.

The FDT audit renders its own text 90° counterclockwise when a suitable portrait GOP and the HII font protocol are available. The physical mode remains 1080×2340 and the text is laid out over 2340×1080, with margins around the first line. If graphics setup or output fails, the application falls back to the firmware text console. Probe rotation is independent of the firmware splash and menu.

On the handset, capture the summary and range pages or use the relay. Retain the ABL HOB address, EFI table count and pointer, DTB sizes, CRC32, byte comparison and audit result. Record unavailable tables, unreadable pointers and input failures as observed. The static wrapper DTB cannot establish runtime coverage.

### Reservation audit v3

Both applications compare the ABL and EFI trees with the same pre-exit memory map snapshot. Each fixed tuple must have exactly one descriptor per touched page. The expected types follow the [Devicetree Specification, reserved memory and UEFI](https://devicetree-specification.readthedocs.io/en/latest/chapter3-devicenodes.html).

| Range | Required evidence |
| --- | --- |
| NOMAP | `EfiReservedMemoryType` (0). IPC SHM and BOOT INFO still each require one covering fixed no-map tuple. |
| RESV, REUSE, CMA, CMA+REUSE with reg | `EfiBootServicesData` (4). Reusable and default CMA pools cannot satisfy either Umi target. |
| DYNAMIC | A nonzero size without reg. Count and display the request separately. Placement and allocation remain untested. |
| MEMRSV | The historical Linux stub removes header reservations. As a conservative project check, require independent type 0 coverage and never credit them to either Umi target. |

Each tree reports counts and the number of failing intervals. Each failing range shows its first affected page with M1-gap, M2-overlap, M3-type or M4-invalid (invalid descriptor). Only interpret `t` as the observed type for M3. Conflicting no-map and reusable/default CMA flags, malformed sizes and overflowing intervals invalidate the scan. A valid frame can contain INCOMPLETE. A v2 PASS only covers the two historical targets. Neither version launches Linux.

The [2026-12-22 handset comparison](../../../docs/xiaomi-umi/evidence/uefi-reservations-v3-20261222/README.md) covers two complete v3 frames. The original FD produced three gaps and a type 0 DFPS mismatch. The rebuilt FD added four reserved resource HOBs without mapping the missing pages and changed DFPS to type 4. Both trees then passed all 21 fixed tuples on Umi. The probe counted one dynamic fastrpc request and no MEMRSV entries.

### Dynamic reservation audit v4

Both apps retain the fixed checks and require a single enabled dynamic request in each tree. Umi expects a reusable fastrpc shared-dma-pool without reg or linux,cma-default, size 32 MiB, alignment 4 MiB and one alloc-ranges tuple [0, 0xffffffff). The end is exclusive. A changed count gives `COUNT`, a different contract gives `CONSTRAINTS`, and a matching request without a suitable window gives `NO-FIT`. All three keep the audit INCOMPLETE.

`FIT` reports the lowest aligned window entirely inside one RAM tuple and outside fixed and MEMRSV ranges. Each page needs exactly one EfiConventionalMemory descriptor in the pre-exit snapshot. Runtime, special-purpose, read-protected and read-only pages are excluded. Adjacent descriptors may cover one window. The probe never allocates the candidate or edits the FDT. Linux may see different free memory and choose another address.

Run `python3 test-fdt-reservations.py "$source_dir"` here with a C compiler, dtc and libfdt-dev. Add `--wrapper-dtb EXTRACTED_DTB` to check the [shared board memory description](../../../devices/xiaomi/umi/hardware/README.md) and test the static wrapper tree with the observed RAM banks. The host projection includes the unallocated DXE heap. QEMU uses synthetic RAM and checks both a fit and a changed alignment.

For a controlled comparison, run `python3 package-ram-diag.py --relay CORRECTED_V3_RECORDER DEBUG_CLANGPDB NEW_RECORDER.img` with the 25d3aea0… input. This keeps the tested BootShim, corrected FD and CSOT DTB. The older b20ae5b9… input retains the original map defects. To test a replacement FD separately, use `package-fdt-publish.py --relay` with the 6727cae1… landscape wrapper. Follow the [replay procedure](usb-replay.md) using the new recorder. Check the screen ID, v4 banner, both summaries, constraints and candidate before interpreting a PASS.

### Landscape firmware UI (Umi only)

The generated `umiLinux` profile uses a Umi-specific GraphicsConsoleDxe derived from the pinned Mu Basecore source. For the inherited single-mode 1080×2340 output, only the text console sees a rotated 2340×1080 BLT view. `BootManagerMenuApp` draws via this text console. The installed GOP and framebuffer geometry are unchanged; the FDT diagnostic still draws directly to the native GOP, so it is not rotated twice. Nonmatching display modes keep the original console path. Physical key mappings are unchanged.

The UEFI boot and no-boot BMPs are rotated within the generated profile; these resources are drawn via the native GOP. The vendor splash shown before UEFI takes control is not affected.

The host-verified recipe uses the newly built FD with the exact BootShim, static Linux CSOT DTB, and RAM FAT from the previously booted landscape FDT diagnostic. Do not substitute the default generated build wrappers: their static DTB differs and their FAT does not contain the probe. An authorized temporary handset boot confirmed the UEFI splash and boot menu in the same landscape orientation as the earlier FDT probe. The new photos do not verify menu key navigation, the no-boot bitmap, or a Linux boot option.

## Runtime FDT publication candidate (2026-12-04)

`UmiFdtPublishDxe` validates the ABL entry HOB's FDT and publishes a byte-identical copy in ACPI reclaim pages. The outer FAT's `/chosen` initrd properties are preserved for this diagnostic. A Linux launcher needs to supply the Linux initramfs separately. The Umi memory map now reserves IPC SHM and BOOT INFO. Probe v2 checks both trees and verifies every target page against the current EFI descriptors.

Run `python3 package-fdt-publish.py TESTED_LANDSCAPE_WRAPPER DEBUG_CLANGPDB NEW_IMAGE` with the physically tested landscape wrapper to retain its BootShim and CSOT DTB. The local candidate used FnNAS base `124e60d11e0a60d7cde64103e3a03420adbbf628` with working-tree changes, firmware source `48bc41218c480519bfd299c22205f44e418df9d0`, and profile `umiLinux DEBUG CLANGPDB AARCH64`. Image SHA-256 `b20ae5b992ccfe978bfc3c35cbb286867ecf991299ed62f81b112b095ad53760`. QEMU serial and landscape diagnostics passed, with the expected incomplete result on virt without the ABL HOB. Archived DTBO index 11 passed against the candidate wrapper DTB. Umi acknowledged temporary boot. Five handset photos in the archive’s `handset/` directory document the completed v2 audit and return to the boot menu. The single EFI FDT entry points to a distinct, byte-identical copy of the ABL tree (527713 bytes, CRC32 `D851D1E7`). Both trees report three RAM tuples and `no-map` for IPC SHM and BOOT INFO. The live EFI map reserves every page of both targets. Build logs, package and hashes are archived under `D:\fnnas-evidence-archive\uefi-fdt-publish-20261204`.

## Umi UFS handoff adapter

Set `UMI_EFI_UFS_HANDOFF_IDENTITY=1` to include `UmiUfsDxe`, the pinned EDK II UFS and
SCSI drivers, and the GPT partition driver. The normal diagnostic and RAM
profiles leave these drivers disabled by default.
Run `python3 -B test-umi-ufs.py` here
for host tests of the adapter, DMA mappings and firmware registration.

The adapter uses the Umi controller at `0x01d84000` from the [CSOT device
tree](../../../devices/xiaomi/umi/boot/abl/baseline/armbian-baseline-umi-csot.dts).
It requires an enabled, idle link and a successful connected-lane UIC
query before taking ownership. It stops the transfer lists before EDK II
reprograms them and disables the controller at ExitBootServices. The generic
stack supplies UFS commands, SCSI block I/O, GPT and FAT. Controller register
definitions follow the [U-Boot Qualcomm UFS
driver](https://qemu.googlesource.com/u-boot/+/0c9c501a87e0070b944ffcd8f0d9942353048f41/drivers/ufs/ufs-qcom.h).
The connected-lane attribute is defined in [Linux UniPro](https://github.com/torvalds/linux/blob/v6.18/include/ufs/unipro.h).

The adapter checks the inherited MMU-500 configuration. For each of the two
Umi UFS stream IDs it accepts an existing bypass entry or temporarily uses
an unused slot for an exact bypass match. It checks the S2CR readback before
enabling the match and refuses conflicting matches, translation and
unsupported configurations. Bypass permits the UFS device
to address physical memory during the test. The adapter stops the controller
and restores the original entries on exit or when the boot application returns.
It allocates uncached, below-4-GiB buffers and uses bounce buffers for streaming
transfers. It does not manage RPMh votes, clocks, regulators or initialize
the QMP PHY. An inactive link is refused. Cold initialization remains open.

The Qualcomm firmware workaround can use a stage-1 context with translation
disabled when BYPASS reads back as FAULT. The implementation follows the
[Linux Qualcomm SMMU workaround](https://github.com/torvalds/linux/blob/v7.3/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c#L455-L475).
It requires a reserved context bank supplied by the platform owner through
`UMI_EFI_UFS_RESERVED_CONTEXT_BANK` alongside
`UMI_EFI_UFS_HANDOFF_IDENTITY=1`. No Umi bank has been established as
reserved, so the option is unset by default. Do not infer ownership from
an empty stream table. Before changing the bank the driver logs `SCTLR`,
`CBAR`, `CBA2R` and `ID2`, checks the register layout and existing
references, and requires the U-Boot `qcom-hyp-smmu` idle-bank shape:
reset `CBAR` type, or stage-1 disabled with VMID `0xff`. It saves the
original `SCTLR`, disables the bank, writes `CBAR=0x10000`, and verifies
both readbacks. On release it disables the bank and restores `CBAR`; if the
firmware refuses to clear a zero original `CBAR` from `0x10000`, the driver
leaves `SCTLR` disabled in the same bypass state used by the Qualcomm Linux
driver and continues. Other context mismatches are logged and returned as
errors rather than entering `CpuDeadLoop()`. When restoring a substituted
FAULT route, the readback check accepts a retained `CBNDX` field instead of
requiring all 32 bits to match. Controller stop waits up to one second,
logs registers on timeout, and returns an error if SMMU restoration fails.
Host tests cover nonzero and zero original `SCTLR`, failed readbacks,
retained `CBNDX`, bypass-`CBAR` retention, and route rollback. This does not
establish hardware ownership; the bank 73 handset run is recorded in the
[bank 73 probe evidence](../../../docs/xiaomi-umi/evidence/uefi-ufs-bank73-20261224.md).
The [handoff review](../../../docs/archive/research/2026-12-24-umi-bank73-handoff.md)
separates DXE visibility, an explicit reservation, and Linux reuse. The
bank 73 host profile models a conflicting stream, exact restoration, and a
retained bypass state that prevents a second adoption. Keep the reservation
unset without a platform grant and a documented return state.

With native fnOS inputs and no ESP UUID, the firmware volume registers
**Umi UFS GPT probe (RAM)**. Use the native [RAM packaging and readback](#ram2-from-a-read-only-fat)
commands with that build. The packer verifies the firmware-volume launcher
against the selected payload and places only `LINUX.EFI` and `INITRD.GZ` on
the FAT. The launcher reads both GPT 1.0 headers and entry arrays through
whole-disk Block I/O on the Umi adapter. It checks header and array CRCs,
reciprocal LBAs, matching disk metadata and identical entries, excluding sector
padding. The probe accepts 512-byte and 4096-byte sectors, fixed 92-byte
headers and at most 1 MiB per array. After verifying
the controller and its transfer lists are disabled and the temporary SMMU
routes are restored, it launches fnOS from the known read-only RAM FAT.
Capture `UmiEsp: physical UFS GPT read verified`,
`UmiUfs: DMA stopped and SMMU routes restored`, and the Linux EFI handoff
from the same boot. A GPT error, an unsuccessful stop or an ambiguous RAM
filesystem prevents the launcher from starting Linux. Record any ABL
fallback separately.

For a separate physical ESP experiment, supply the native fnOS inputs and
`UMI_EFI_FNOS_ESP_UUID`. The firmware option requires the unique matching UFS
ESP. Once the launcher has staged the kernel and initramfs, installed the
initrd provider and published the Linux FDT, it stops the controller and
checks route restoration before calling `StartImage`. On failure it restores
the FDT, removes the provider and unloads the child. The exit event remains
a fallback for other paths.
The UFS pass-through rejects writes, including automatic GPT repair. The
[two-copy handset run](../../../docs/xiaomi-umi/evidence/uefi-gpt-mirror-20261224.md)
verified both GPT copies and DMA shutdown before the RAM EFI handoff.
Physical ESP boot still requires handset evidence.

### Read-only Umi SMMU survey

Set `UMI_EFI_SMMU_SURVEY=1` to include the survey DXE driver. It is mutually
exclusive with `UMI_EFI_UFS_HANDOFF_IDENTITY`. For a temporary fnOS RAM
wrapper, supply the native fnOS inputs and runtime reset, leaving the ESP UUID
unset. The driver reads only the global SMMU register page. It logs the
same snapshot twice, tagging every line with `UMI_SMMU_SURVEY v2.1` or
`UMI_SMMU_SURVEY v2.2`. Each copy has its own begin and end markers.
CRC32 covers little-endian 32-bit CR0, ID0, ID1 followed by each active
slot index, SMR and S2CR in ascending order. The `UFS` mask uses bit 0 for SID 0xE0 and bit 1
for SID 0x4E0. An `incomplete` marker means the layout or mapping was
unsupported. No context-bank registers or stream routes are written.

The survey reports the non-secure view at DXE time. It cannot establish
ownership of a context bank or access to secure-world mappings. Do not choose
a bank solely because the survey shows no reference to it.

For one boot's ramoops, run `python3 verify-umi-smmu-survey.py --require-crc LOG`
from this directory. Retain the original log and the reported copy status.
One complete, consistent copy suffices. Conflicting valid copies fail and
the validator never splices partial copies. Omit the flag only to inspect
legacy frames without CRC. The [damaged device log](../../../docs/xiaomi-umi/evidence/uefi-smmu-survey-20261223.md)
remains a partial observation.

#### Temporary fnOS relay without SSH

For the debug image with current-boot ACM journal replay, run
`python3 prepare-fnos-survey.py BOOT SHA256 ROOT_UUID BUSYBOX_DEB INTERMEDIATE`
from this directory. Use the pinned ARM64 BusyBox package. Supply the resulting
intermediate file and its printed digest as the native fnOS build and packaging
inputs above, with runtime reset and the survey enabled. Use only the final
RAM wrapper for temporary boot. Keep both inputs local. Never flash the
intermediate image.

The initramfs hook runs before udev moves /dev. It filters v2 records from
the previous systemd archive and a read-only pstore mount into the kernel log,
then preloads QRTR before the Wi-Fi probe. It does not install files on the
root volume. Normal fnOS startup can replace the archive. Keep a single ACM
replay and check each source separately with
`python3 verify-umi-smmu-survey.py --relay current LOG` and
`python3 verify-umi-smmu-survey.py --relay archive LOG`. Both require CRC.
The archive alone cannot identify its boot. Compare QRTR registration, the
ath11k warning, udev and OVS timing against the [baseline](../../../docs/xiaomi-umi/evidence/uefi-survey-v2-20261224-retry.md).

## Acceptance gates

| Area | State |
| --- | --- |
| Source/submodule pinning and license provenance | Pinned; fetch helper added |
| Linux-only DSC/FDF and Umi overlay | Generated from pinned source; explicit required nested submodule pins added; UEFI build succeeded |
| Archived experimental wrappers | The older v1 and v2 artifacts both used 2048-byte pages and a five-byte placeholder ramdisk |
| Fastboot RAM boot | The full-FD/Linux-DTB wrapper reached the Silicium boot manager on Umi; photos retained |
| GOP and physical keys | On CSOT, the FDT app showed a readable 90° counterclockwise landscape view, advanced through three range pages, and returned to the portrait boot menu when Volume Up was pressed on the final page |
| UEFI splash and firmware boot menu landscape | Passed on the CSOT handset via temporary boot: photos confirm the Project Silicium splash and the boot device menu upright in landscape. |
| Memory map | [7.3.10 on Umi CSOT](../../../docs/xiaomi-umi/evidence/uefi-linux-73-20261223/device.md) reported 76 final EFI descriptors, matching types across all 21 fixed DT tuples, and a 32 MiB dynamic fastrpc pool at 0xde000000. [A v4 pre-exit audit](../../../docs/xiaomi-umi/evidence/uefi-memrsv-20261224.md) later verified one Umi sample with zero MEMRSV entries; this does not establish coverage for other builds or handoffs |
| EFI diagnostic apps | Both apps observed on Umi. The runtime audit showed all three RAM tuples and both target `no-map` reservations across its three range pages. The original profile reported zero EFI FDT entries. The publication candidate reported one and passed the byte and page checks |
| Linux EFI Stub, DTB, initramfs, ExitBootServices | [7.3.10 RAM2 on Umi CSOT](../../../docs/xiaomi-umi/evidence/uefi-linux-73-20261223/device.md) reached /umi-efi PID 1. [Native fnOS](../../../docs/xiaomi-umi/evidence/uefi-power-fnos-20261223.md) mounted its root and entered systemd over EFI |
| EFI Runtime reset | [7.3.10 cold](../../../docs/xiaomi-umi/evidence/uefi-runtime-reset-20261223/device.md), [warm](../../../docs/xiaomi-umi/evidence/uefi-runtime-warm-20261223/reset.md) and [shutdown](../../../docs/xiaomi-umi/evidence/uefi-power-fnos-20261223.md) were tested on Umi CSOT |
| Read-only SMMU survey | [Both copies passed CRC on Umi CSOT](../../../docs/xiaomi-umi/evidence/uefi-survey-v2-20261224-qrtr.md). No visible UFS match or evidence of an exclusive context bank |
| UFS DXE / block I/O / ESP / GRUB | After the [routing failure](../../../docs/xiaomi-umi/evidence/uefi-ufs-device-20261223.md), the [bank 73 probe](../../../docs/xiaomi-umi/evidence/uefi-ufs-bank73-20261224.md) verified GPT reads and RAM EFI handoff on Umi. The [platform DMA contract](../../../docs/archive/research/2026-12-24-umi-ufs-dma-ownership.md), physical ESP boot, cold initialization and GRUB remain unverified |
| Persistent install and OTA kernel selection | Not implemented |

The official ARM ISO inspection is recorded in [the ISO audit](../../../docs/xiaomi-umi/uefi/official-arm-iso-audit.md). It has an ARM64 EFI installer, but no Xiaomi Umi DTB and is not Umi boot evidence.
