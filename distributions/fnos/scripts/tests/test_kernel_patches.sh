#!/usr/bin/env bash
# Exercise the upstream priority policy without fetching Linux.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../.." && pwd)
source "$repo/platforms/qualcomm/sm8250/kernel/source.sh"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
linux=$work/linux
git init -q "$linux"
git -C "$linux" config user.name Umi-CI
git -C "$linux" config user.email umi-ci@example.invalid
mkdir -p "$linux/drivers" "$linux/arch/arm64/boot/dts" "$work/driver-patches" "$work/board-patches"
board=arch/arm64/boot/dts/umi.dts
printf 'original driver\n' > "$linux/drivers/example.c"
printf 'original helper\n' > "$linux/drivers/helper.c"
printf 'original board\n' > "$linux/$board"
git -C "$linux" add .
git -C "$linux" commit -qm baseline
umi_linux_locked_commit=$(git -C "$linux" rev-parse HEAD)

printf 'downstream driver\n' > "$linux/drivers/example.c"
printf 'downstream helper\n' > "$linux/drivers/helper.c"
printf 'downstream board\n' > "$linux/$board"
git -C "$linux" diff -- drivers > "$work/driver-patches/9998-driver.patch"
git -C "$linux" diff -- "$board" > "$work/board-patches/9999-board.patch"
for series in driver board; do
    (cd "$work/$series-patches"; sha256sum --text -- *.patch) > "$work/$series.series"
done
git -C "$linux" restore .

printf 'upstream driver\n' > "$linux/drivers/example.c"
printf 'upstream board\n' > "$linux/$board"
git -C "$linux" commit -qam upstream
selected=$(git -C "$linux" rev-parse HEAD)
for series in driver board; do
    if apply_umi_armbian_patches "$linux" "$selected" "$work/$series-patches" "$work/manifest.tsv" "$work/$series.series"; then
        echo "Unexpected success for unknown $series conflict" >&2
        exit 1
    fi
    grep -q $'\tconflict\t' "$work/manifest.tsv"
done
grep -Fxq 'upstream driver' "$linux/drivers/example.c"
grep -Fxq 'original helper' "$linux/drivers/helper.c"
grep -Fxq 'upstream board' "$linux/$board"
git -C "$linux" diff --exit-code
git -C "$linux" checkout -q --detach "$umi_linux_locked_commit"
apply_umi_armbian_patches "$linux" "$umi_linux_locked_commit" "$work/driver-patches" "$work/manifest.tsv" "$work/driver.series"
grep -q $'\tapplied\t' "$work/manifest.tsv"
apply_umi_armbian_patches "$linux" "$umi_linux_locked_commit" "$work/driver-patches" "$work/manifest.tsv" "$work/driver.series"
grep -q $'\talready-present\t' "$work/manifest.tsv"
echo 'PASS: strict patch series and provenance'

# The 7.3 dispatcher must verify all source inputs and reject an unrelated tree.
git -C "$linux" restore .
printf '7.3.10\t%s\n' "$umi_linux_locked_commit" > "$work/kernel-source.tsv"
if bash "$repo/distributions/fnos/kernel/apply-compat.sh" "$work" \
        "$repo/platforms/qualcomm/sm8250" 2> "$work/trim-conflict.log"; then
    echo 'Unexpected success applying the 7.3 delta to an unrelated tree' >&2
    exit 1
fi
grep -Eq '^0001-zfs-rcu-export\.patch[[:space:]][0-9a-f]{64}[[:space:]]conflict[[:space:]]7\.3 native compatibility delta$' \
    "$work/trim-patches.tsv"
git -C "$linux" diff --exit-code
echo 'PASS: 7.3 source inventory and strict conflict rejection'

# Use the real application entry with a two-patch synthetic series, retaining
# the original source inventory and the three project compatibility inputs.
compat="$work/compat"
port="$compat/patches/7.3"
mkdir -p "$port"
cp "$repo/distributions/fnos/kernel/"{apply-compat-7.3.sh,0075-*.patch,0078-*.patch} "$compat/"
cp "$repo/distributions/fnos/kernel/apply-upstream-backports.sh" "$compat/"
mkdir "$port/upstream-7.4"
cp "$work/driver-patches/9998-driver.patch" "$port/upstream-7.4/fixture.patch"
(cd "$port/upstream-7.4"; sha256sum --text fixture.patch) > "$port/upstream-7.4.series"
cp "$repo/distributions/fnos/kernel/patches/7.3/sources.tsv" "$port/"
cp "$work/driver-patches/9998-driver.patch" "$port/0001-driver.patch"
cp "$work/board-patches/9999-board.patch" "$port/0002-board.patch"
(cd "$port"; sha256sum --text -- *.patch) > "$port/series"
platform="$repo/platforms/qualcomm/sm8250"

# The Umi series intentionally omits these private hardware extensions.
for omitted in 0013-event-report-ata.patch 0014-bonding-extensions.patch 0015-acpi-pci-logging.patch; do
    [[ ! -e $repo/distributions/fnos/kernel/patches/7.3/$omitted ]]
done
for source in 0001-event_report 0002-ata-ACPI 0007-PCI-quirk 0008-ACPICA 0013-event_report 0053-bonding 0054-bonding; do
    grep -Eq "^$source[^[:space:]]*[[:space:]][0-9a-f]{64}[[:space:]]reviewed-skip[[:space:]]" \
        "$repo/distributions/fnos/kernel/patches/7.3/sources.tsv"
done

# Upstream input validation must precede fnOS changes and manifest replacement.
printf 'previous manifest\n' > "$work/trim-patches.tsv"
printf '\n' >> "$port/upstream-7.4/fixture.patch"
if bash "$compat/apply-compat-7.3.sh" "$work" "$platform"; then
    echo 'Unexpected success for an upstream digest mismatch in the full entry' >&2; exit 1
fi
git -C "$linux" diff --exit-code
grep -Fxq 'previous manifest' "$work/trim-patches.tsv"
cp "$work/driver-patches/9998-driver.patch" "$port/upstream-7.4/fixture.patch"

# A late content conflict must leave the earlier applicable patch untouched.
printf 'changed board context\n' > "$linux/$board"
if bash "$compat/apply-compat-7.3.sh" "$work" "$platform" 2> "$work/trim-conflict.log"; then
    echo 'Unexpected success for a later 7.3 patch conflict' >&2; exit 1
fi
grep -Eq '^0002-board\.patch[[:space:]][0-9a-f]{64}[[:space:]]conflict' "$work/trim-patches.tsv"
grep -Fxq 'original driver' "$linux/drivers/example.c"
grep -Fxq 'changed board context' "$linux/$board"
git -C "$linux" restore -- "$board"

# A digest mismatch discovered in the later patch must also prevent mutation.
printf '\n' >> "$port/0002-board.patch"
if bash "$compat/apply-compat-7.3.sh" "$work" "$platform"; then
    echo 'Unexpected success for a 7.3 patch digest mismatch' >&2; exit 1
fi
grep -Eq '^0002-board\.patch[[:space:]][0-9a-f]{64}[[:space:]]conflict[[:space:]]7\.3 patch digest mismatch$' "$work/trim-patches.tsv"
git -C "$linux" diff --exit-code
cp "$work/board-patches/9999-board.patch" "$port/0002-board.patch"

bash "$compat/apply-compat-7.3.sh" "$work" "$platform"
grep -Fxq 'downstream driver' "$linux/drivers/example.c"
grep -Fxq 'downstream board' "$linux/$board"
[[ $(grep -c $'\tapplied\t' "$work/trim-patches.tsv") == 2 ]]
grep -Eq '^fixture\.patch[[:space:]][0-9a-f]{64}[[:space:]]already-present' "$work/trim-patches.tsv"
grep -Eq '^0001-driver\.patch[[:space:]][0-9a-f]{64}[[:space:]]applied' "$work/trim-patches.tsv"
grep -Eq '^0002-board\.patch[[:space:]][0-9a-f]{64}[[:space:]]applied' "$work/trim-patches.tsv"
echo 'PASS: 7.3 ordered application and atomic conflict/digest rejection'

# Upstream context depends on the fnOS stage. A conflict there leaves that
# stage applied, so a retry must start with a fresh Linux tree.
git -C "$linux" restore .
printf 'unexpected board\n' > "$linux/$board"
git -C "$linux" diff -- "$board" > "$port/upstream-7.4/conflict.patch"
git -C "$linux" restore -- "$board"
(cd "$port/upstream-7.4"; sha256sum --text fixture.patch conflict.patch) > "$port/upstream-7.4.series"
if bash "$compat/apply-compat-7.3.sh" "$work" "$platform"; then
    echo 'Unexpected success for upstream context conflict in the full entry' >&2; exit 1
fi
grep -Fxq 'downstream board' "$linux/$board"
grep -Eq '^conflict\.patch[[:space:]][0-9a-f]{64}[[:space:]]conflict' "$work/trim-patches.tsv"
echo 'PASS: upstream context failure preserves fnOS stage and records conflict'

# Test the upstream stage independently, including repeat application and
# rejection before mutation when a later patch has a bad digest or context.
git -C "$linux" restore .
upstream="$compat/apply-upstream-backports.sh"
cp "$work/board-patches/9999-board.patch" "$port/upstream-7.4/second.patch"
(cd "$port/upstream-7.4"; sha256sum --text fixture.patch second.patch) > "$port/upstream-7.4.series"
printf 'unexpected board\n' > "$linux/$board"
if bash "$upstream" "$linux" "$work/upstream.tsv"; then
    echo 'Unexpected success for upstream context conflict' >&2; exit 1
fi
grep -Fxq 'original driver' "$linux/drivers/example.c"
git -C "$linux" restore -- "$board"
printf '\n' >> "$port/upstream-7.4/second.patch"
if bash "$upstream" "$linux" "$work/upstream.tsv"; then
    echo 'Unexpected success for upstream digest mismatch' >&2; exit 1
fi
grep -Fxq 'original driver' "$linux/drivers/example.c"
cp "$work/board-patches/9999-board.patch" "$port/upstream-7.4/second.patch"
bash "$upstream" "$linux" "$work/upstream.tsv"
[[ $(grep -c $'\tapplied\t' "$work/upstream.tsv") == 2 ]]
bash "$upstream" "$linux" "$work/upstream.tsv"
[[ $(grep -c $'\talready-present\t' "$work/upstream.tsv") == 2 ]]
echo 'PASS: upstream backport preflight, application and repeat detection'
