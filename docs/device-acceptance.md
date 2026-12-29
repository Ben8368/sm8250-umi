# Device acceptance (manual only)

A CI build, QEMU run, image manifest or Fastboot `OKAY` is not physical acceptance. CI never connects to a phone or writes its partitions.

1. When the user requests flashing, write the requested project images directly and reboot after successful writes. No device queries, readback, historical identity comparison or repeated checks are required. See the [native flash procedure](flash-acceptance.md).
2. Record the project source SHA, firmware or Linux revision, profile and artifact SHA-256. For CI inputs, record the repository, branch, Run ID and Attempt.
3. Keep kernel, userspace, and OTA results separate. Retain the actual device log and digests. Do not treat a historic acceptance as acceptance of a newly built image.
4. Promote only with the local [release tool procedure](xiaomi-umi/release.md). Release CI only audits already-promoted metadata; it does not promote or flash.

## Official ARM64 media

Internal UFS installation follows the [Recovery design](architecture/umi-recovery.md).
Verify Recovery boot with an unavailable system partition, target boundaries, both
GPT copies, other LUNs and data preservation. Test interrupted installation and
reinstallation before declaring internal installation supported.

For the `efi-touch` build, check that the display stays usable after touch initialization.
Exercise tap and release, drag cancellation, volume up/down and power confirmation
in the firmware menu. With an OTG installation drive attached, select USB EFI
and verify GRUB and the installer display on the phone. Check whether the stock
installer receives input separately from the firmware menu.

1. Boot the original EFI media with U-Boot. Record the transport, selected EFI entry, working Umi DTB, installer kernel and whether the graphical interface can render.
2. Verify the running installer can read its source and identify the external target by model and capacity. For the first install, use a dedicated external disk and verify that it boots from its ESP after removing the source media.
3. Qualify internal UFS separately. Check whether the installer accepts existing partitions and keeps both copies of the vendor GPT and other LUNs intact.
4. Record the installed kernel, hardware and official OTA results separately from the installer session.
