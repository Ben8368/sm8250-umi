# Select the checked-in display snapshot using the shared source pins.
[[ ${CSOT_REFRESH:-90} == 90 ]] || { echo 'Unsupported CSOT refresh override' >&2; exit 2; }
display_source=$platform/sources/display-90
lab_source=$platform/sources/board-lab
declare -A display_pins=()
while read -r profile revision extra || [[ -n $profile ]]; do
    if [[ ! $profile =~ ^(60|90|lab)$ || ! $revision =~ ^[0-9a-f]{40}$ ||
          -n $extra || -v 'display_pins[$profile]' ]]; then
        echo 'Invalid or duplicate entry in display-source-revisions.txt' >&2
        exit 1
    fi
    display_pins[$profile]=$revision
done < "$platform/sources/display-source-revisions.txt"
if ((${#display_pins[@]} != 3)); then
    echo 'Missing profile in display-source-revisions.txt' >&2
    exit 1
fi
display_source_rev=${display_pins[90]}
lab_source_rev=${display_pins[lab]}
