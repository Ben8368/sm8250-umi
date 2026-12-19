# Shared Linux Stable source selection and historical Umi boot donor identity.
# GitHub-hosted runners can reach the Stable maintainer's mirror even when
# git.kernel.org is unavailable there. Never accept an arbitrary URL override.
case ${UMI_LINUX_SOURCE:-kernel.org} in
    kernel.org) umi_linux_repo=https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git ;;
    stable-mirror) umi_linux_repo=https://github.com/gregkh/linux.git ;;
    *) echo 'UMI_LINUX_SOURCE must be kernel.org or stable-mirror.' >&2; return 2 ;;
esac
umi_linux_locked_version=6.18.60
umi_linux_locked_commit=f45ed76d6791cf72ff1265ee93511175bbbc2f18
umi_linux_version_pattern='(6\.18|7\.3)\.(0|[1-9][0-9]*)'
umi_boot_donor_url=https://github.com/misaka-link/umi-linux/releases/download/v2026-09-27/boot-umi-csot-ovf-wifi6-gpu-oc-final.img
umi_boot_donor_sha256=a7e4d341e35a663683bf41a8fe99d472bc6b8568aa1b54b05901dc7e9f2d842a

read_umi_linux_pin() {
    local requested=$1 pin=$2 version commit
    local -a lines=()
    [[ -f $pin ]] && mapfile -t lines < "$pin" || {
        echo 'UMI_LINUX_PIN must name a local kernel-source.tsv file.' >&2; return 2;
    }
    if ((${#lines[@]} != 1)) ||
        [[ ! ${lines[0]} =~ ^($umi_linux_version_pattern)$'\t'([a-f0-9]{40})$ ]]; then
        echo 'Linux pin must contain one final 6.18.y or 7.3.y version and a full commit separated by a tab.' >&2
        return 2
    fi
    version=${BASH_REMATCH[1]} commit=${BASH_REMATCH[4]}
    [[ $requested != locked ]] || requested=$umi_linux_locked_version
    if [[ $requested == auto-6.18 && $version == 6.18.* ]]; then
        requested=$version
    fi
    if [[ $requested != auto && $requested != "$version" ]] ||
        [[ $version == "$umi_linux_locked_version" && $commit != "$umi_linux_locked_commit" ]]; then
        echo 'Linux pin disagrees with the requested version or historical lock.' >&2
        return 2
    fi
    printf '%s\t%s\n' "$version" "$commit"
}

resolve_umi_linux() {
    local requested=${1:-auto} refs ref object version candidate picked series
    if [[ -n ${2:-} ]]; then
        read_umi_linux_pin "$requested" "$2"
        return
    fi
    case $requested in
        locked|"$umi_linux_locked_version")
            printf '%s\t%s\n' "$umi_linux_locked_version" "$umi_linux_locked_commit"
            return
            ;;
        auto|auto-6.18)
            series=7.3
            [[ $requested != auto-6.18 ]] || series=6.18
            refs=$(git ls-remote --tags -- "$umi_linux_repo" "refs/tags/v$series.*") || return ;;
        *)
            if [[ ! $requested =~ ^$umi_linux_version_pattern$ ]]; then
                echo 'Select locked, auto, auto-6.18 or a concrete 6.18.x or 7.3.x version.' >&2
                return 2
            fi
            series=${requested%.*}
            refs=$(git ls-remote --tags -- "$umi_linux_repo" "refs/tags/v$requested" "refs/tags/v$requested^{}") || return
            ;;
    esac

    # Sort only final tags within the requested series.
    local -A commits=() peeled=()
    while read -r object ref; do
        [[ $object =~ ^[0-9a-f]{40}$ &&
            $ref =~ ^refs/tags/v($umi_linux_version_pattern)(\^\{\})?$ ]] || continue
        version=${BASH_REMATCH[1]}
        [[ ${version%.*} == "$series" ]] || continue
        if [[ -n ${BASH_REMATCH[4]} ]]; then
            peeled[$version]=$object
        else
            commits[$version]=$object
        fi
    done <<< "$refs"
    if [[ $requested == auto || $requested == auto-6.18 ]]; then
        picked=$(printf '%s\n' "${!commits[@]}" | LC_ALL=C sort -V | tail -n 1)
    else
        picked=$requested
    fi
    if [[ -z $picked || ! -v 'commits[$picked]' ]]; then
        echo "Linux Stable has no matching release for $requested ($series.y)." >&2
        return 1
    fi
    candidate=${peeled[$picked]:-${commits[$picked]}}
    printf '%s\t%s\n' "$picked" "$candidate"
}

# Only named, reviewed omissions. A digest binds the decision to the exact patch.
apply_umi_armbian_patches() {
    local linux=$1 selected=$2 patches=$3 manifest=$4 file name sha reason status replacement replacement_sha
    local series=$5 line expected omission
    local -A seen=() omissions=()
    local -a files=()
    printf 'patch\tsha256\tstatus\treason\n' > "$manifest" || return
    # Check the entire series and its exact bytes before changing any Linux file.
    while IFS= read -r line || [[ -n $line ]]; do
        [[ -z $line || $line == \#* ]] && continue
        omission=
        if [[ $line =~ ^skip\ ([0-9a-f]{64})\ \ ([A-Za-z0-9._+-]+\.patch)\ (.+)$ ]]; then
            expected=${BASH_REMATCH[1]} name=${BASH_REMATCH[2]} omission=${BASH_REMATCH[3]}
        elif [[ $line =~ ^([0-9a-f]{64})\ \ ([A-Za-z0-9._+-]+\.patch)$ ]]; then
            expected=${BASH_REMATCH[1]} name=${BASH_REMATCH[2]}
        else
            echo 'Invalid Armbian series entry.' >&2; return 1
        fi
        file=$patches/$name
        if [[ -v 'seen[$name]' || ! -f $file || -L $file ]]; then
            echo "Duplicate or missing Armbian patch: $name" >&2; return 1
        fi
        sha=$(sha256sum < "$file") || return
        if [[ ${sha%% *} != "$expected" ]]; then
            printf '%s\t%s\tconflict\tArmbian series digest mismatch\n' "$name" "${sha%% *}" >> "$manifest"
            return 1
        fi
        files+=("$file")
        seen[$name]=$expected
        if [[ $omission ]]; then
            omissions[$name]=$omission
        fi
    done < "$series" || return
    ((${#files[@]})) || { echo 'Empty Armbian patch series' >&2; return 1; }
    for file in "${files[@]}"; do
        name=${file##*/}
        sha=$(sha256sum < "$file") || return
        sha=${sha%% *}
        if [[ $sha != "${seen[$name]}" ]]; then
            printf '%s\t%s\tconflict\tArmbian series digest changed after preflight\n' "$name" "$sha" >> "$manifest"
            return 1
        fi
        printf '\n=== %s ===\n' "$name"
        if [[ -v 'omissions[$name]' ]]; then
            printf '%s\t%s\treviewed-skip\t%s\n' "$name" "$sha" "${omissions[$name]}" >> "$manifest"
            continue
        fi
        reason=
        # These exact Stable commits share the common SoundWire lifecycle.
        if [[ ( $selected == 2c7bb1d0212c23234a9f85123eb7a36eecc76776 ||
                $selected == 18432203ad73e7a43af5a25973d8c8f0746a8121 ||
                $selected == a3c82e3f4eda6662daba4bc5b67b4078cc76aa60 ) &&
            $name:$sha == 0005-ASoC-qcom-sm8250-Add-tdm-support.patch:0862b20784dfe2f1fb605623302cbe9aaa00894eaef6306c3050f6f29b9250f5 ]]; then
            replacement=$(dirname -- "${BASH_SOURCE[0]}")/patches/sm8250-6.18/0074-ASoC-qcom-sm8250-rebase-tdm-on-common-sdw.patch
            replacement_sha=$(sha256sum < "$replacement") || return
            replacement_sha=${replacement_sha%% *}
            if ! git -C "$linux" apply --check "$replacement" || ! git -C "$linux" apply "$replacement"; then
                printf '%s\t%s\tconflict\tTDM rebase failed on Linux %s\n' "$name" "$sha" "$selected" >> "$manifest"
                return 1
            fi
            printf '%s\t%s\treplaced\tArmbian TDM retained with common SoundWire lifecycle\n' "$name" "$sha" >> "$manifest"
            printf '%s\t%s\tapplied\tTDM-only hw_params callback on Linux %s\n' "${replacement##*/}" "$replacement_sha" "$selected" >> "$manifest"
            continue
        fi
        # Native and lab CSOT both use the upstream DSI manager. These two
        # patches only modify that file, which CSOT used to restore from HEAD.
        case "$name:$sha" in
            0002-drm-dsi-emit-panel-turn-on-off-signal-to-touchscreen.patch:610e0e8e19c4d376787faf485512c7805634a2a5070ab85cf2e916dda27a9619) reason='Native Umi panel does not use the Armbian touchscreen notifier' ;;
            0009-drm-msm-dsi-change-sync-mode-to-sync-on-DSI0-rather-.patch:18a0c76656351b0bdbc645f0d6982295e208f376467499a5d36ad42b85e9fc23) reason='Native Umi uses upstream DSI synchronization' ;;
        esac
        if [[ $selected != "$umi_linux_locked_commit" ]]; then
            case "$name:$sha" in
                0017-ASoC-cs35l45-disable-power-managerment.patch:684f3026b50ccecea31e50c06bd4192d0dfa350be68903a53a5855fd9f99c09d) reason='Codec change and its revert are omitted as a pair' ;;
                0033-Revert-ASoC-cs35l45-disable-power-managerment.patch:7760c58194e80f644aa695525db25734487b983b9caeee244f0a442780d7d9a4) reason='Codec change and its revert are omitted as a pair' ;;
                0061-Revert-misc-fastrpc-Rename-tgid-and-pid-to-client_id.patch:ee7aad7b886281f782d0af65272f6a20d8af00633ca815e2b17255ba7ac13341) reason='Keep upstream FastRPC client identity' ;;
                0062-Revert-misc-fastrpc-Add-support-for-multiple-PD-from.patch:1d3f411232cdf7c6b71f9a5ccfd8b44736797131339c3cef6e45ad512d0e6403) reason='Keep upstream FastRPC multi-PD support' ;;
            esac
        fi
        if [[ -n $reason ]]; then
            status=reviewed-skip
        elif git -C "$linux" apply --reverse --check -- "$file" 2>/dev/null; then
            status=already-present
        elif patch -d "$linux" --dry-run --batch --forward --fuzz=0 -p1 < "$file" &&
             patch -d "$linux" --batch --forward --fuzz=0 -p1 < "$file"; then
            status=applied
        else
            printf '%s\t%s\tconflict\tUnreviewed patch failure\n' "$name" "$sha" >> "$manifest"
            echo "Unreviewed Armbian patch conflict: $name on $selected" >&2
            return 1
        fi
        printf '%s\t%s\t%s\t%s\n' "$name" "$sha" "$status" "$reason" >> "$manifest"
    done
}
