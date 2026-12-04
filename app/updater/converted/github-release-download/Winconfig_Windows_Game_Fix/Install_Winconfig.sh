#!/bin/bash

# ===== BUA updater registration adapter =====
bua_github_release_register() {
    local bua_values

    bua_values=$(
        python3 <<'PYBUAWIN'
import hashlib
import json
import re
import urllib.request

owner = "DRLEdition19"
repo = "DRLEdition_Interface"

# BUA_LATEST_VERSIONS_V1: no GitHub API call. The updater passes this
# repo's latest release in BUA_LATEST_RELEASE: its tag, id and upload time
# from app/latest-versions.json on BUA's main, and its files from the
# release's web page.
import os as _bua_os
release = json.loads(_bua_os.environ.get("BUA_LATEST_RELEASE") or "null")
if not isinstance(release, dict) or not release.get("tag_name"):
    raise SystemExit(f"{owner}/{repo} is not in latest-versions.json")

candidates = []

for asset in release.get("assets") or []:
    name = str(asset.get("name") or "")
    download_url = str(
        asset.get("browser_download_url") or ""
    )

    m = re.fullmatch(
        r"Winconfig_Files_full_"
        r"([0-9]+(?:\.[0-9]+)*)\.DRL",
        name,
        re.I,
    )

    if not m or not download_url:
        continue

    version = m.group(1)

    key = tuple(
        int(x)
        for x in version.split(".")
    )

    candidates.append(
        (
            key,
            version,
            name,
            download_url,
            asset,
        )
    )

if not candidates:
    raise SystemExit(
        "No current Winconfig full payload asset found"
    )

_candidates = sorted(
    candidates,
    key=lambda item: item[0],
)

_key, version, name, download_url, asset = _candidates[-1]

identity_payload = {
    "release_id": release.get("id"),
    "asset_id": asset.get("id"),
    "asset_name": name,
    "asset_size": asset.get("size"),
    "asset_updated_at": asset.get("updated_at"),
}

digest = hashlib.sha256(
    json.dumps(
        identity_payload,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
).hexdigest()

identity = (
    "winconfig:"
    + version
    + ":"
    + digest
)

print(version)
print(identity)
print(download_url)
PYBUAWIN
    ) || return 1

    local bua_version
    local bua_identity
    local bua_payload_url

    bua_version=$(
        printf '%s\n' "$bua_values" |
            sed -n '1p'
    )

    bua_identity=$(
        printf '%s\n' "$bua_values" |
            sed -n '2p'
    )

    bua_payload_url=$(
        printf '%s\n' "$bua_values" |
            sed -n '3p'
    )

    if [[ -z "$bua_version" || -z "$bua_identity" || -z "$bua_payload_url" ]]; then
        echo "Unable to determine Winconfig parent payload." >&2
        return 1
    fi

    bua_register \
        "$bua_version" \
        "github_release" \
        "DRLEdition19" \
        "DRLEdition_Interface" \
        "custom" \
        "" \
        "" \
        "" \
        "$bua_identity" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "" \
        "$bua_payload_url"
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
