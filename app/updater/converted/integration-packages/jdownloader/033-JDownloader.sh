#!/bin/bash

# ===== BUA integration registration adapter =====

bua_integration_identity() {
    python3 - <<'PYBUAJD'
import re
import urllib.request

url = "https://svn.jdownloader.org/build.php"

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
    r"Latest\s+Revision:\s*(?:</?[^>]+>\s*)*([0-9]+)",
    text,
    re.I,
)

if not m:
    m = re.search(
        r"Latest\s+Revision:\D*([0-9]+)",
        text,
        re.I,
    )

if not m:
    raise SystemExit(
        "Unable to determine latest JDownloader revision"
    )

version = m.group(1)

print(version)
print("jdownloader-revision:" + version)
print(url)
PYBUAJD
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
        "JDownloader" \
        "JDownloader" \
        "client_self_update" \
        "command" \
        "" \
        "" \
        "$identity" \
        "" \
        "python3 -c 'import json; print(json.load(open("/userdata/system/add-ons/jdownloader/jd2/build.json"))["JDownloaderRevision"])'" \
        "^([0-9]+)$" \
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
