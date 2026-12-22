# fnOS compatibility on Linux 7.3.y

The patch series is a native-kernel rebase of the immutable TRIM community
snapshot `6e24d881` and the three project compatibility fixes. The individual
original patches, authors, licensing statements and SHA-256 values are retained
in the platform source snapshot and `sources.tsv`. The comparison baseline is
Linux v6.18.68 (`a3c82e3f4eda6662daba4bc5b67b4078cc76aa60`), with the original
110 patches and local fixes replayed in order. The target is Linux v7.3.10
(`ea5adf2e9e933a41805de530979d773340ee0cc0`).

The port keeps native 7.3 Btrfs and VFS directory-operation, delegation and
locking interfaces, while carrying TRIM ACL, flags, mount metadata, trashbin,
TRIMAFS2, NFS, unused-space hints and the existing ARM64 permission ABI.
The MD rebase retains the fnOS DFR, resync-hint, bitmap, fast-discard and
superblock extensions. Native reshape checkpoint handling remains in place;
the downstream shortcut that skips uncheckpointed reshape ranges is omitted.
The private llbitmap resync-mode implementation is kept in place of the
upstream lazy-initial-recovery mechanism. Runtime array compatibility and
recovery behavior require dedicated storage regression on expendable media.

The older Btrfs version replacement and 6.18 API bridge are superseded by
native Btrfs. x86-only features, desktop firmware quirks and wired Ethernet
drivers for hardware outside Umi scope are listed as reviewed omissions.
The Umi display staging uses the native DRM fbdev lifetime implementation.

Linux 7.3 also puts kernel threads in a private nullfs. Volume recognition
uses the kernel's pinned `userspace_init_fs` root and its sequence lock, so
the initramfs handoff does not leave `/volN` mounts unregistered. The original
volume traversal and ACL checks continue to decide application access.
The guest regression probe in `distributions/fnos/scripts/tests/probe_umi_trim_volume.py`
requires two separate, empty Btrfs `trimacl` mounts after the real root has
been entered. Mount one at `/vol1` and one outside `/volN`, then run the probe
as root with both mount paths. It checks application script execution,
restricted read/write access and traversal rejection on the unregistered mount.

## Maintaining the series

`series` lists SHA-256 digests and patch names in application order. The
application entry validates the original source inventory in `sources.tsv` and
all series entries before changing Linux. It preflights each patch, applies the
entire series in one Git operation, and records each digest and disposition in
the build's `trim-patches.tsv`. Unknown context conflicts stop the build.

The series separates whole-file diffs from the original cumulative patch
(`f434a141ec8df7c548468f422a3db104c2da7df044ae487e0cfed5587fdbc42d`),
retaining shared hooks in the VFS core and coupled DFR, bitmap, resync and RAID
changes together. Each file belongs to one patch so that preflight can check
the full series before applying it. Compile and test the full series.

| Patches | Scope |
| --- | --- |
| 0001–0002 | ZFS RCU export and block-layer unused-space hints |
| 0003–0008 | Shared VFS hooks, ACL, flags, VFS operations, trashbin, TRIMAFS2 |
| 0009–0011 | Btrfs, ext4 and NFS integration |
| 0012 | MD/RAID, DFR, llbitmap, resync hints and superblock ABI |
| 0016 | Quota limit semantics |

Later 7.3.y tags are selected automatically. Rebase conflicting patches on the
selected Linux commit, review shared interfaces, update their digests in
`series`, and test the complete kernel. Keep fnOS storage and permission ABI
and native upstream safety fixes. The optional Event Report/ATA restart,
bonding and ACPI/PCI logging patches were omitted for the Umi profile.
Their original source entries and omission reasons remain in `sources.tsv`.
The prior patch versions remain in Git history and the earlier validation
record. Generic ATA, ACPI, PCI and bonding support remains available through
the native Linux implementations and configuration.

## Linux 7.4 Btrfs backports

After the fnOS compatibility series, `apply-upstream-backports.sh` checks
`upstream-7.4.series` and applies the two independent upstream changes in
`upstream-7.4/`. Their exact bytes and dispositions are recorded in
`trim-patches.tsv`. A reverse check recognizes changes already present in a
later Stable release. An unknown context conflict stops the build.
Upstream patch digests are checked before the fnOS tree is modified. Context
checks run after the fnOS stage. If a context check or application fails,
start the build in a fresh work directory with a clean Linux tree. The partial
manifest is diagnostic and cannot be used to resume the build.

| Upstream commit | Scope |
| --- | --- |
| [1ffc274692e4](https://github.com/torvalds/linux/commit/1ffc274692e4bd2cd085e6e6b4a710c5644e12c9) | Limit the data copied by the logical-to-inode ioctl to the returned entries. |
| [aec8248642ce](https://github.com/torvalds/linux/commit/aec8248642ce734dcc2991c069e8edfcf90770c8) | Require full fsync after encoded writes to protect data and checksum ordering. |

The first change benefits callers using large ioctl buffers with few results.
The second is a correctness fix relevant to encoded writes, including
`btrfs receive`. Umi throughput, latency and runtime behavior remain unmeasured.
Several other candidates, including the small-LLC scheduler scan change and
UFS clock-gating fixes, were already present in the reviewed v7.3.10 baseline.
Recheck the complete fnOS series when selecting a newer Stable tag.
