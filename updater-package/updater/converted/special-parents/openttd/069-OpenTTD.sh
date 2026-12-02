#!/bin/bash

# ===== BUA OpenTTD integration registration adapter =====

bua_openttd_identity() {
    python3 - <<'PYBUAOTT'
import hashlib
import json
import subprocess

config = json.loads('{"package_id":"openttd","display_version":"rolling","artifacts":[{"kind":"large","url":"https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/openttd/extra/openttd.AppImage"}]}')

artifacts = []

for item in config["artifacts"]:
    url = item["url"]

    result = subprocess.run(
        ["curl", "-fsSIL", url],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
    )

    if result.returncode != 0:
        raise SystemExit(
            "Unable to inspect OpenTTD artifact"
        )

    etag = ""
    modified = ""
    length = ""

    for line in result.stdout.splitlines():
        low = line.lower()

        if low.startswith("etag:"):
            etag = line.split(":", 1)[1].strip()
        elif low.startswith("last-modified:"):
            modified = line.split(":", 1)[1].strip()
        elif low.startswith("content-length:"):
            length = line.split(":", 1)[1].strip()

    artifacts.append({
        "url": url,
        "etag": etag,
        "last_modified": modified,
        "content_length": length,
    })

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
PYBUAOTT
}

if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    values="$(
        bua_openttd_identity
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
        "openttd" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity"

    exit $?
fi

# ===== end BUA OpenTTD integration registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
