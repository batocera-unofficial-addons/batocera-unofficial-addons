#!/bin/bash

# ===== BUA integration registration adapter =====

bua_integration_identity() {
    python3 - <<'PYBUAWM'
import json
import urllib.request

owner = "Gr3gorywolf"
repo = "batocera_wine_manager"

# BUA_LATEST_VERSIONS_V1: no GitHub API call. The updater passes this
# repo's latest release in BUA_LATEST_RELEASE: its tag, id and upload time
# from app/latest-versions.json on BUA's main, and its files from the
# release's web page.
import os as _bua_os
release = json.loads(_bua_os.environ.get("BUA_LATEST_RELEASE") or "null")
if not isinstance(release, dict) or not release.get("tag_name"):
    raise SystemExit(f"{owner}/{repo} is not in latest-versions.json")

tag = str(
    release.get("tag_name") or ""
).strip()

if not tag:
    raise SystemExit(
        "Unable to determine Wine Manager release tag"
    )

asset_url = ""

for asset in release.get("assets") or []:
    name = str(asset.get("name") or "")
    if name == "batocera_wine_manager.zip":
        asset_url = str(
            asset.get("browser_download_url") or ""
        ).strip()
        break

if not asset_url:
    raise SystemExit(
        "Wine Manager release asset not found"
    )

print(tag)
print("wine-manager:" + tag)
print(asset_url)
PYBUAWM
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
        "github_release" \
        "Gr3gorywolf" \
        "batocera_wine_manager" \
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
