# Source locks and provenance

| Input | Pin and source | Licensing / use |
| --- | --- | --- |
| Linux Stable | [Resolver](../../platforms/qualcomm/sm8250/kernel/source.sh) uses final 6.18.y tags and peeled commits from kernel.org by default, or Stable maintainer Greg Kroah-Hartman’s `gregkh/linux` mirror (`UMI_LINUX_SOURCE=stable-mirror`, used by Actions); historical pin `f45ed76d6791cf72ff1265ee93511175bbbc2f18` (6.18.60) | GPL-2.0-only Linux, with Linux per-file exceptions; exact selected commit logged |
| Historical Android donor | Same lock pins `misaka-link/umi-linux` `v2026-09-27` asset by archived SHA-256, not a moving branch | GPL Linux/DTS baseline; do not assume bundled third-party material is redistributable |
| Armbian and TRIM snapshots | [Vendored source directory](../../platforms/qualcomm/sm8250/sources), imported Armbian `34f492406aed63269c88a5e0063cbac6a029e6a3` and `CharlesGool/fnOS-cust-kernel` at `6e24d88179117e46c78ce3023b793f3f2b93b444`, including patch series | GPL and file-level notices; audit and retain corresponding source |
| MiSeed display and lab | [Revision pins](../../platforms/qualcomm/sm8250/sources/display-source-revisions.txt); checked-in 60 Hz, 90 Hz and lab snapshots | Mixed AGPL/GPL/BSD; original files and identifiers remain authoritative |
| Umi EDK2 | [Source and submodule lock](../../boot/loaders/edk2/source-lock.json), `reAAAq/uefi-umi` at `48bc41218c480519bfd299c22205f44e418df9d0` | BSD-2-Clause-Patent upstream, submodule licenses still apply; fetched separately |
| Official fnOS archive | [1253 archive lock](../../distributions/fnos/sources/fnos-upstream.lock), byte count and SHA-256 | Official ARM64 userspace; legacy public FnNAS release is an archive mirror only, not a source or workflow dependency. Equivalent local archived bytes work offline. No verified replacement endpoint was adopted. |
| Signed fnOS pointers | `fnos-arm64.lock` is historical pending verified digest; `fnos-arm64-uefi-iso.lock` is separately audited recovery media, not the native image donor | Do not publish signed URL queries or vendor payloads |
| OpenZFS and FFmpeg | [OpenZFS archive lock](../../tools/build/openzfs-source.lock) and [FFmpeg archive lock](../../devices/xiaomi/umi/userspace/ffmpeg/source.lock) | Optional components; review source and redistribution obligations separately |
| Vendor firmware and DTBO | Privately supplied stock firmware archive or device-appropriate DTBO preflight; hash in build evidence; no binaries imported by migration | Xiaomi/Qualcomm and other per-component terms |

CI attaches build inputs and logs where permitted; exact Actions SHAs are in each workflow. Copy final kernel build log, compiler identity, `kernel-source.tsv`, patch manifests, `.config`, DTB/Image checksums, profile and package `SHA256SUMS` together. Keep per-file SPDX and [NOTICE](../../NOTICE.md) with source distribution. A branch tip, an unsigned URL, a display ID, or a successful CI badge alone is not a source lock.

## Reviewed archive lock format

Flat TOML: `version` (candidate upstream tag) and `upstream` (owner/repo) are the first two lines. `reviewed_tag` records the tag reviewed by a maintainer. `revision` is the peeled commit SHA. `archive`, `url`, and `sha256` identify the exact source bytes. OpenZFS uses the official release asset. FFmpeg uses the commit-specific archive of the upstream mirror. The build scripts and fnOS media build record read their source metadata from these locks.

Renovate proposes OpenZFS tags from stable GitHub Releases and FFmpeg tags from the upstream mirror. It edits only `version`. Before merge, resolve the official tag to its commit, obtain and verify the exact archive and its SHA-256, update the reviewed fields, and test compatibility. Check OpenZFS against the selected kernel and donor userspace and FFmpeg against the media-service ABI. The offline check validates field consistency and rejects an unreviewed version. The builders verify the staged archive hash before extraction. The upstream tag mapping and compatibility require separate evidence.

Use [the source staging entry point](../../tools/source/fetch.sh) with `openzfs` or `ffmpeg` and a new destination before an offline build. For packaged kernels, set `UMI_ZFS_ARCHIVE` or place the locked filename in `UMI_BASE_INPUT_DIR`. Hosted CI fetches the source explicitly when no cached inputs are configured. For the optional media library, set `UMI_MEDIASRV_FFMPEG_ARCHIVE` to the staged file.

Future U-Boot locks will use the same fields under the owning boot layer once an upstream and build path are approved. U-Boot remains planned as described in [PRODUCT](../PRODUCT.md).
