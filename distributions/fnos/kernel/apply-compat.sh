#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Apply the fnOS storage and legacy permission compatibility to a prepared Linux tree.
set -euo pipefail
[[ $# == 2 ]] || { echo "Usage: $0 KERNEL_WORK_DIR PLATFORM_SOURCE_DIR" >&2; exit 2; }
work=$(realpath -e -- "$1")
platform=$(realpath -e -- "$2")
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$work"
read -r linux_version linux_rev < kernel-source.tsv
[[ $(git -C linux rev-parse HEAD) == "$linux_rev" ]]
if [[ $linux_version == 7.3.* ]]; then
    exec bash "$here/apply-compat-7.3.sh" "$work" "$platform"
fi
stable_btrfs_fixes=false
linux_6_18_68=a3c82e3f4eda6662daba4bc5b67b4078cc76aa60
case "$linux_rev" in
    18432203ad73e7a43af5a25973d8c8f0746a8121|"$linux_6_18_68")
        stable_btrfs_fixes=true ;;
esac
trim="$platform/sources/trim-community-6e24d881/patches/kernel"
manifest="$work/trim-patches.tsv"
: > "$manifest"
while IFS= read -r patch || [[ -n $patch ]]; do
    [[ -z $patch || $patch == \#* ]] && continue
    [[ $patch =~ ^[A-Za-z0-9._+-]+\.patch$ && -f $trim/$patch ]] || {
        echo "Invalid trim patch: $patch" >&2; exit 1;
    }
    digest=$(sha256sum "$trim/$patch"); digest=${digest%% *}
    rebase= reason=
    # 6.18.67 and 6.18.68 retain the writeback and zoned context from 6.18.66.
    if [[ $linux_rev == 2c7bb1d0212c23234a9f85123eb7a36eecc76776 || $stable_btrfs_fixes == true ]]; then
        case "$patch:$digest" in
            0015-trimacl-WIP-Kconfig-attr.c-trim_acl.c.patch:80c6c9075371ddbe50c6e8dd7e6f33c64183ef51329512281a92f3fc7aab91d0)
                rebase=trimacl; reason='super_block writeback context' ;;
            0043-btrfs-7.0.9-btrfs.patch:55328ba2d9d2e113f1805e09d04cef9056e60a86accff275f314e1ee626b7799)
                rebase=btrfs; reason='retain zoned write-pointer reset and retry/error handling'
                if [[ $stable_btrfs_fixes == true ]]; then
                    rebase=btrfs-67
                    reason+='; preserve Stable task-work accounting, reflink locking, and RCU rollback'
                    if [[ $linux_rev == "$linux_6_18_68" ]]; then
                        rebase=btrfs-68
                        reason+='; match Stable fs-verity verification context'
                    fi
                fi ;;
            0045-btrfs-6.18-API-7.0-btrfs-6.19-7.0.patch:81da8f483d0320b59a3f49a77fa39dcadb07da4d35df1b0aece682b4e1eaaaf9)
                if [[ $stable_btrfs_fixes == true ]]; then
                    rebase=btrfs-api-67
                    reason='retain Stable io_tw_req ABI and positive-only accounting'
                    if [[ $linux_rev == "$linux_6_18_68" ]]; then
                        rebase=btrfs-api-68
                        reason+='; retain Stable block-range fs-verity verification'
                    fi
                fi ;;
        esac
    fi
    if [[ $linux_rev == "$linux_6_18_68" &&
          $patch:$digest == 0022-r8169-Realtek-RSS-MSI-X-RFC-v1-RTL8127.patch:7b99ae7df76e41f09c0a62736e4d48dcc189300fab6b8d5532df2b7e843a1b39 ]]; then
        rebase=r8169-rx-overflow
        reason='preserve Stable RX overflow acknowledgement during NAPI polling'
    fi
    if [[ $rebase ]]; then
        rebased="$work/$patch.$linux_rev"
        python3 "$here/rebase-trim-patch-6.18.66.py" "$rebase" "$trim/$patch" "$rebased"
        if ! git -C linux apply --whitespace=nowarn "$rebased"; then
            printf '%s\t%s\tconflict\n' "$patch" "$digest" >> "$manifest"
            exit 1
        fi
        rebased_digest=$(sha256sum "$rebased"); rebased_digest=${rebased_digest%% *}
        printf '%s\t%s\trebased\t%s; applied patch SHA256 %s\n' \
            "$patch" "$digest" "$reason" "$rebased_digest" >> "$manifest"
        continue
    fi
    if git -C linux apply --whitespace=nowarn "$trim/$patch"; then
        printf '%s\t%s\tapplied\n' "$patch" "$digest" >> "$manifest"
    else
        printf '%s\t%s\tconflict\n' "$patch" "$digest" >> "$manifest"
        exit 1
    fi
done < "$trim/series"
for fix in "$platform/sources/trimafs-vm-arm64.patch" \
           "$here/0075-fs-honor-fnos-legacy-faccessat-read-check.patch"; do
    digest=$(sha256sum "$fix"); digest=${digest%% *}
    git -C linux apply --whitespace=nowarn "$fix" || {
        printf '%s\t%s\tconflict\n' "${fix##*/}" "$digest" >> "$manifest"; exit 1;
    }
    printf '%s\t%s\tapplied\n' "${fix##*/}" "$digest" >> "$manifest"
done

# TRIM 0043 can remove the Stable abort on a failed inode update.
# Check the result of the entire series, including any later Btrfs patches.
fix="$here/0078-btrfs-restore-abort-on-inode-update-failure.patch"
digest=$(sha256sum < "$fix"); digest=${digest%% *}
reason='Restore Stable 9588850bfa75c78ce73c2f6f72544d19d2e9beb6 after TRIM'
if [[ $digest != b4b3963eb7008efaf4a28e11388b49672970088329c51679756c9becf46114dd ]]; then
    printf '%s\t%s\tconflict\tStable patch digest mismatch\n' "${fix##*/}" "$digest" >> "$manifest"
    exit 1
elif git -C linux apply --reverse --check -- "$fix" 2>/dev/null; then
    status=already-present
elif git -C linux apply -- "$fix"; then
    status=applied
else
    printf '%s\t%s\tconflict\t%s\n' "${fix##*/}" "$digest" "$reason" >> "$manifest"
    exit 1
fi
printf '%s\t%s\t%s\t%s\n' "${fix##*/}" "$digest" "$status" "$reason" >> "$manifest"
