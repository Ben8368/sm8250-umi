# fnOS compatibility on Linux 7.3.y

The cumulative patch is a native-kernel rebase of the immutable TRIM community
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

The application entry validates every original patch digest and series order,
then checks and applies the cumulative patch with Git. Later 7.3.y stable tags
are selected automatically; any conflicting source context stops the build.
The individual review dispositions and cumulative patch digest are included in
the build's `trim-patches.tsv`.
