#!/bin/bash

# ===== BUA registration-only integration adapter =====

bua_integration_identity() {
    python3 - <<'PYBUA'
import hashlib
import json
import urllib.request

config = json.loads('{"package_id":"super-smash-bros-cmc-plus","display_version":"rolling","artifacts":[{"kind":"large","url":"https://drive.usercontent.google.com/download?id=1Qizzji8stAHTDQSwHX3QoBq3vf6iXNrN&export=download&authuser=0&confirm=t"}]}')

artifacts = []

for item in config["artifacts"]:
    url = item["url"]

    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={
            "User-Agent": "BUA-Updater",
            "Cache-Control": "no-cache",
        },
    )

    with urllib.request.urlopen(
        req,
        timeout=30,
    ) as response:
        final_url = response.geturl()

        metadata = {
            "url": url,
            "final_url": final_url,
            "etag": response.headers.get("ETag") or "",
            "last_modified": (
                response.headers.get("Last-Modified") or ""
            ),
            "content_length": (
                response.headers.get("Content-Length") or ""
            ),
        }

    artifacts.append(metadata)

payload = {
    "package_id": config["package_id"],
    "display_version": config["display_version"],
    "artifacts": artifacts,
}

serialized = json.dumps(
    payload,
    sort_keys=True,
    separators=(",", ":"),
).encode("utf-8")

digest = hashlib.sha256(
    serialized
).hexdigest()

print(config["display_version"])
print(
    "integration:"
    + config["package_id"]
    + ":"
    + digest
)
PYBUA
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

    bua_register \
        "$version" \
        "integration_asset" \
        "BUA" \
        "windows/cmc+" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity"

    exit $?
fi

# ===== end BUA registration-only integration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
