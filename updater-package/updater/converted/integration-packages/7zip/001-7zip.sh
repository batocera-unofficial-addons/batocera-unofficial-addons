#!/usr/bin/env bash

# ===== BUA integration registration adapter =====

bua_integration_identity() {
    python3 - <<'PYBUA7ZIP'
import hashlib
import re
import urllib.parse
import urllib.request

page_url = "https://www.7-zip.org/download.html"

req = urllib.request.Request(
    page_url,
    headers={
        "User-Agent": "BUA-Updater",
        "Cache-Control": "no-cache",
    },
)

with urllib.request.urlopen(
    req,
    timeout=25,
) as response:
    html = response.read().decode(
        "utf-8",
        "replace",
    )

version_match = re.search(
    r"Download\s+7-Zip\s+([0-9]+\.[0-9]+)",
    html,
    re.I,
)

if not version_match:
    raise SystemExit(
        "Unable to determine latest 7-Zip version"
    )

version = version_match.group(1)

digits = version.replace(".", "")

asset_match = re.search(
    r'href=["\']([^"\']*7z'
    + re.escape(digits)
    + r'-x64\.exe)["\']',
    html,
    re.I,
)

if not asset_match:
    raise SystemExit(
        "Unable to determine latest 7-Zip x64 installer"
    )

url = urllib.parse.urljoin(
    page_url,
    asset_match.group(1),
)

identity = (
    "7zip:"
    + version
    + ":"
    + hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()
)

print(version)
print(identity)
print(url)
PYBUA7ZIP
}

if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    values="$(
        bua_integration_identity
    )" || exit 1

    version="$(
        printf '%s\n' "$values" |
            sed -n '1p'
    )"

    identity="$(
        printf '%s\n' "$values" |
            sed -n '2p'
    )"

    url="$(
        printf '%s\n' "$values" |
            sed -n '3p'
    )"

    bua_register \
        "$version" \
        "vendor_web" \
        "7-zip.org" \
        "7-Zip" \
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
        "$url"

    exit $?
fi

# ===== end BUA integration registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
