#!/bin/bash

# Get Batocera's main version (43 for "43", "43.1" or a modified "43xyz")
version=$(batocera-version 2>/dev/null | grep -o '^[0-9]*')
if [ -z "$version" ] || [ "$version" -lt 38 ]; then
    dialog --title "Extras" --msgbox "Extras needs Batocera 38 or newer (this is ${version:-unknown})." 8 60
    exit 1
fi

# Extras has a release for each Batocera version; main is for the newest one
base="https://github.com/git-developer/batocera-extra/tarball"
archive=$(mktemp)
trap 'rm -f "${archive:?}"' EXIT
echo "Downloading Extras for Batocera $version..."
if ! curl -fsSL -o "$archive" "$base/batocera-$version"; then
    if [ "$version" -le 44 ] || ! curl -fsSL -o "$archive" "$base/main"; then
        dialog --title "Extras" --msgbox "Failed to download Extras for Batocera $version." 8 60
        exit 1
    fi
fi

mkdir -p /userdata/extra
if ! tar -xzf "$archive" --strip-components 1 -C /userdata/extra; then
    dialog --title "Extras" --msgbox "Failed to unpack Extras." 8 60
    exit 1
fi
/userdata/extra/bin/extra-services register
