#!/bin/bash

# ===== BUA VLC upstream registration adapter =====
bua_vlc_register() {
    local bua_values

    bua_values=$(
        python3 <<'PYBUAVLC'
import hashlib
import re
import urllib.request

url = "https://downloads.videolan.org/vlc/last/"

req = urllib.request.Request(
    url,
    headers={
        "User-Agent": "Mozilla/5.0 BUA-Updater",
        "Cache-Control": "no-cache",
    },
)

with urllib.request.urlopen(
    req,
    timeout=25,
) as response:
    text = response.read().decode(
        "utf-8",
        errors="replace",
    )

versions = sorted(
    set(
        re.findall(
            r'vlc-([0-9]+\.[0-9]+\.[0-9]+)\.tar\.xz',
            text,
        )
    )
)

if not versions:
    raise SystemExit(
        "Unable to determine VLC version"
    )

def version_key(value):
    return tuple(
        int(part)
        for part in value.split(".")
    )

version = max(
    versions,
    key=version_key,
)

relevant = sorted(
    line.strip()
    for line in text.splitlines()
    if (
        f"vlc-{version}" in line
        or "sha256" in line.lower()
    )
)

digest = hashlib.sha256(
    "\n".join(relevant).encode("utf-8")
).hexdigest()

print(version)
print(
    f"videolan-last:{version}:{digest}"
)
PYBUAVLC
    ) || return 1

    local bua_version
    local bua_identity

    bua_version=$(
        printf '%s\n' "$bua_values" |
            sed -n '1p'
    )

    bua_identity=$(
        printf '%s\n' "$bua_values" |
            sed -n '2p'
    )

    if [[ -z "$bua_version" || -z "$bua_identity" ]]; then
        echo "Unable to determine VLC upstream identity." >&2
        return 1
    fi

    bua_register \
        "$bua_version" \
        "vendor_web" \
        "VideoLAN" \
        "VLC" \
        "custom" \
        "" \
        "" \
        "" \
        "$bua_identity"
}

if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    bua_vlc_register
    exit $?
fi
# ===== end BUA VLC upstream registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
