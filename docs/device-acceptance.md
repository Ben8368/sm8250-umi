# Device acceptance (manual only)

A CI build, QEMU run, image manifest or Fastboot `OKAY` is not physical acceptance. CI never connects to a phone or writes its partitions.

1. When the user requests flashing, write the requested project images directly and reboot after successful writes. No device queries, readback, historical identity comparison or repeated checks are required. See the [native flash procedure](flash-acceptance.md).
2. For acceptance evidence, record the source SHA, Linux Stable SHA, profile and kernel package SHA-256. If sourced from CI, also record repository, branch, Run ID and Attempt.
3. Keep kernel, userspace, and OTA results separate. Retain the actual device log and digests. Do not treat a historic acceptance as acceptance of a newly built image.
4. Promote only with the local [release tool procedure](xiaomi-umi/release.md). Release CI only audits already-promoted metadata; it does not promote or flash.
