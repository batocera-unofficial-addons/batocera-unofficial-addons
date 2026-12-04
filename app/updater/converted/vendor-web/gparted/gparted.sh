#!/bin/bash

# ===== BUA GParted upstream registration adapter =====
bua_gparted_register() {
    local bua_values

    bua_values=$(
        python3 <<'PYBUAGPARTED'
import hashlib
import re
import urllib.request

url = "https://gparted.org/"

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

match = re.search(
    r'Stable\s+release:\s*'
    r'(?:<[^>]+>\s*)*'
    r'GParted\s+'
    r'([0-9]+\.[0-9]+\.[0-9]+)',
    text,
    re.I | re.S,
)

if not match:
    match = re.search(
        r'GParted\s+'
        r'([0-9]+\.[0-9]+\.[0-9]+)',
        text,
        re.I,
    )

if not match:
    raise SystemExit(
        "Unable to determine GParted stable version"
    )

version = match.group(1)

relevant = sorted(
    line.strip()
    for line in text.splitlines()
    if (
        "Stable release" in line
        or f"GParted {version}" in line
    )
)

digest = hashlib.sha256(
    "\n".join(relevant).encode("utf-8")
).hexdigest()

print(version)
print(
    f"gparted-web:{version}:{digest}"
)
PYBUAGPARTED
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
        echo "Unable to determine GParted upstream identity." >&2
        return 1
    fi

    bua_register \
        "$bua_version" \
        "vendor_web" \
        "GParted" \
        "GParted" \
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

    bua_gparted_register
    exit $?
fi
# ===== end BUA GParted upstream registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
