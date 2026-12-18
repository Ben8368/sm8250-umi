# Select the single checked-in Umi adaptation snapshot.
display_source=$platform/sources/display-90
declare -A display_pins=()
while read -r profile revision extra || [[ -n $profile ]]; do
    if [[ $profile != 90 || ! $revision =~ ^[0-9a-f]{40} ||
          -n $extra || -v 'display_pins[$profile]' ]]; then
        echo 'Invalid or duplicate entry in display-source-revisions.txt' >&2
        exit 1
    fi
    display_pins[$profile]=$revision
done < "$platform/sources/display-source-revisions.txt"
if ((${#display_pins[@]} != 1)); then
    echo 'Expected one 90 Hz source pin in display-source-revisions.txt' >&2
    exit 1
fi
display_source_rev=${display_pins[90]}
