#!/bin/bash

# Create the target directory
mkdir -p ~/add-ons/.dep 2>/dev/null
cd ~/add-ons/.dep || exit 1

# Define the GitHub API URL
API_URL="https://api.github.com/repos/batocera-unofficial-addons/batocera-unofficial-addons/contents/.dep"

# Fetch the file list (size and URL) from the GitHub API
files=$(curl -fsSL --retry 3 "$API_URL" | jq -r '.[] | select(.type == "file") | "\(.size) \(.download_url)"')
if [ -z "$files" ]; then
    echo "Could not get the list of dependencies from GitHub. Exiting."
    exit 1
fi

# Download each file from the list; a file is only replaced by a complete one
failed=""
while read -r size url; do
    name="${url##*/}"
    echo "Downloading $name..."
    if wget --tries=10 --no-cache --no-cookies -q -O "$name.new" "$url" && [ "$(stat -c %s "$name.new")" = "$size" ]; then
        chmod a+rx "$name.new"
        mv -f "$name.new" "$name"
    else
        rm -f "${name:?}.new"
        failed="$failed $name"
    fi
done <<< "$files"

if [ -n "$failed" ]; then
    echo "These dependencies could not be downloaded:$failed"
    exit 1
fi
echo "All dependencies downloaded."
