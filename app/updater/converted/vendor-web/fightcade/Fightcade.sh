#!/bin/bash

# ===== BUA Fightcade upstream registration adapter =====

bua_fightcade_identity() {
    python3 <<'PYBUAFC'
import hashlib
import subprocess

url = (
    "https://web.fightcade.com/download/"
    "Fightcade-linux-latest.tar.gz"
)

headers = subprocess.check_output(
    ["curl", "-fsSIL", url],
    text=True,
)

etag = ""
last_modified = ""
content_length = ""

for line in headers.splitlines():
    lower = line.lower()

    if lower.startswith("etag:"):
        etag = line.split(":", 1)[1].strip()

    elif lower.startswith("last-modified:"):
        last_modified = line.split(
            ":", 1
        )[1].strip()

    elif lower.startswith("content-length:"):
        content_length = line.split(
            ":", 1
        )[1].strip()

if not any(
    (
        etag,
        last_modified,
        content_length,
    )
):
    raise SystemExit(
        "Unable to determine Fightcade artifact identity"
    )

payload = "\n".join(
    [
        etag,
        last_modified,
        content_length,
    ]
).encode("utf-8")

digest = hashlib.sha256(
    payload
).hexdigest()

print(
    "fightcade-web:"
    + digest
)
PYBUAFC
}


bua_fightcade_installed_version() {
    local url
    url="https://web.fightcade.com/download/Fightcade-linux-latest.tar.gz"

    curl -fsSL "$url" \
        | tar -xOzf - Fightcade/VERSION.txt
}


bua_fightcade_register_check() {
    local identity

    identity=$(
        bua_fightcade_identity
    ) || return 1

    [[ -n "$identity" ]] || return 1

    bua_register \
        "latest" \
        "vendor_web" \
        "Fightcade" \
        "Fightcade" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity"
}


bua_fightcade_register_installed() {
    local identity
    local version

    identity=$(
        bua_fightcade_identity
    ) || return 1

    version=$(
        bua_fightcade_installed_version
    ) || return 1

    version=$(
        printf '%s' "$version" |
            tr -d '\r\n'
    )

    [[ -n "$identity" ]] || return 1
    [[ -n "$version" ]] || return 1

    bua_register \
        "$version" \
        "vendor_web" \
        "Fightcade" \
        "Fightcade" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity"
}


if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    # Cheap metadata-only path:
    # HEAD request only; no 165 MB archive download.
    bua_fightcade_register_check
    exit $?
fi

# ===== end BUA Fightcade upstream registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
