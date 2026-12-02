#!/bin/bash

# ===== BUA updater registration adapter =====
bua_github_release_register() {
    local bua_values

    bua_values=$(
        python3 <<'PYBUASTEAM'
import re
import urllib.request

url = (
    "https://client-update.steamstatic.com/"
    "steam_client_ubuntu12"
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
    timeout=25,
) as response:
    text = response.read().decode(
        "utf-8",
        "replace",
    )

m = re.search(
    r'"version"\s*"([0-9]+)"',
    text,
)

if not m:
    raise SystemExit(
        "Unable to determine Steam client version"
    )

version = m.group(1)

print(version)
print("steam-client:" + version)
print(url)
PYBUASTEAM
    ) || return 1

    local bua_version
    local bua_identity
    local bua_url

    bua_version=$(
        printf '%s\n' "$bua_values" |
            sed -n '1p'
    )

    bua_identity=$(
        printf '%s\n' "$bua_values" |
            sed -n '2p'
    )

    bua_url=$(
        printf '%s\n' "$bua_values" |
            sed -n '3p'
    )

    if [[ -z "$bua_version" || -z "$bua_identity" ]]; then
        echo "Unable to determine Steam client identity." >&2
        return 1
    fi

    bua_register \
        "$bua_version" \
        "steam_client_manifest" \
        "Valve" \
        "steam_client_ubuntu12" \
        "client_self_update" \
        "command" \
        "" \
        "" \
        "$bua_identity" \
        "" \
        "sed -n 's/^[[:space:]]*\"version\"[[:space:]]*\"\\([0-9][0-9]*\\)\".*/\\1/p' /userdata/system/add-ons/steam/.local/share/Steam/package/steam_client_ubuntu12.manifest | head -1" \
        "^([0-9]+)$" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "$bua_url"
}


if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper is unavailable." >&2
        exit 1
    fi

    bua_github_release_register
    exit $?
fi
# ===== end BUA updater registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
