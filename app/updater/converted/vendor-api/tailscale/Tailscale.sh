#!/bin/bash

# ===== BUA Tailscale vendor API registration adapter =====

bua_tailscale_identity() {
    python3 <<'PYBUATS'
import json
import platform
import urllib.request

arch_map = {
    "x86_64": "amd64",
    "amd64": "amd64",
    "aarch64": "arm64",
    "arm64": "arm64",
    "armv7l": "arm",
    "armv6l": "arm",
}

machine = platform.machine()

arch = arch_map.get(machine)

if not arch:
    raise SystemExit(
        "Unsupported Tailscale architecture: "
        + machine
    )

url = (
    "https://pkgs.tailscale.com/"
    "stable/?mode=json"
)

req = urllib.request.Request(
    url,
    headers={
        "User-Agent": "BUA-Updater",
        "Cache-Control": "no-cache",
    },
)

with urllib.request.urlopen(
    req,
    timeout=20,
) as response:
    data = json.load(response)

version = str(
    data.get("TarballsVersion")
    or data.get("Version")
    or ""
).strip()

tarballs = data.get(
    "Tarballs",
    {},
)

filename = str(
    tarballs.get(arch)
    or ""
).strip()

if not version:
    raise SystemExit(
        "Tailscale version unavailable"
    )

if not filename:
    raise SystemExit(
        "Tailscale tarball unavailable for "
        + arch
    )

identity = (
    "tailscale:"
    + arch
    + ":"
    + version
    + ":"
    + filename
)

download_url = (
    "https://pkgs.tailscale.com/stable/"
    + filename
)

print(version)
print(identity)
print(download_url)
PYBUATS
}


if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    values="$(
        bua_tailscale_identity
    )" || exit 1

    version="$(
        printf '%s\n' "$values" |
            sed -n '1p'
    )"

    identity="$(
        printf '%s\n' "$values" |
            sed -n '2p'
    )"

    payload_url="$(
        printf '%s\n' "$values" |
            sed -n '3p'
    )"

    bua_register \
        "$version" \
        "vendor_api" \
        "Tailscale" \
        "pkgs.tailscale.com" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "$payload_url"

    exit $?
fi

# ===== end BUA Tailscale vendor API registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
