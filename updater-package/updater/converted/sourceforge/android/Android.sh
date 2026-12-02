#!/bin/bash

# ===== BUA Android/BlissOS variant registration adapter =====

BUA_ANDROID_STATE_DIR="/userdata/system/configs/bat-drl/Android"
BUA_ANDROID_VARIANT_FILE="${BUA_ANDROID_STATE_DIR}/bua-variant.json"

bua_android_variant_metadata() {
    local variant="$1"

    case "$variant" in
        blissos16-generic)
            printf '%s\n' \
                "16.9.7" \
                "https://sinalbr.dl.sourceforge.net/project/blissos-x86/Official/BlissOS16/Gapps/Generic/Bliss-v16.9.7-x86_64-OFFICIAL-gapps-20241011.iso?viasf=1"
            ;;

        blissos16-go)
            printf '%s\n' \
                "16.9.7" \
                "https://sinalbr.dl.sourceforge.net/project/blissos-x86/Official/BlissOS16/Gapps/Go/Bliss-Go-v16.9.7-x86_64-OFFICIAL-gapps-20241012.iso?viasf=1"
            ;;

        *)
            return 1
            ;;
    esac
}


bua_android_identity() {
    local variant="$1"

    python3 - "$variant" <<'PYBUAANDROID'
import hashlib
import html
import re
import sys
import urllib.request

variant = sys.argv[1]

variants = {
    "blissos16-generic": {
        "page": (
            "https://sourceforge.net/projects/"
            "blissos-x86/files/Official/"
            "BlissOS16/Gapps/Generic/"
        ),
        "pattern": re.compile(
            r'Bliss-v'
            r'([0-9]+\.[0-9]+\.[0-9]+)'
            r'-x86_64-OFFICIAL-gapps-'
            r'([0-9]{8})\.iso'
        ),
    },

    "blissos16-go": {
        "page": (
            "https://sourceforge.net/projects/"
            "blissos-x86/files/Official/"
            "BlissOS16/Gapps/Go/"
        ),
        "pattern": re.compile(
            r'Bliss-Go-v'
            r'([0-9]+\.[0-9]+\.[0-9]+)'
            r'-x86_64-OFFICIAL-gapps-'
            r'([0-9]{8})\.iso'
        ),
    },
}

config = variants.get(
    variant
)

if not config:
    raise SystemExit(
        f"Unknown Android variant: {variant}"
    )

req = urllib.request.Request(
    config["page"],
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

text = html.unescape(text)

def version_key(value):
    return tuple(
        int(part)
        for part in value.split(".")
    )

found = []

for match in config["pattern"].finditer(text):
    version = match.group(1)
    build_date = match.group(2)
    filename = match.group(0)

    found.append(
        (
            version_key(version),
            build_date,
            version,
            filename,
        )
    )

if not found:
    raise SystemExit(
        "Unable to determine latest BlissOS "
        f"release for {variant}"
    )

found.sort(
    reverse=True
)

_, build_date, version, filename = (
    found[0]
)

payload = "\n".join(
    [
        variant,
        version,
        build_date,
        filename,
    ]
).encode("utf-8")

digest = hashlib.sha256(
    payload
).hexdigest()

identity = (
    "sourceforge:"
    + variant
    + ":"
    + version
    + ":"
    + build_date
    + ":"
    + digest
)

print(version)
print(identity)
PYBUAANDROID
}


bua_android_register_variant() {
    local variant="$1"
    local values
    local version
    local identity

    values="$(
        bua_android_identity "$variant"
    )" || return 1

    version="$(
        printf '%s\n' "$values" |
            sed -n '1p'
    )"

    identity="$(
        printf '%s\n' "$values" |
            sed -n '2p'
    )"

    [[ -n "$version" ]] || return 1
    [[ -n "$identity" ]] || return 1

    bua_register \
        "$version" \
        "sourceforge" \
        "BlissOS" \
        "blissos-x86" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity" \
        "$variant"
}


bua_android_read_saved_variant() {
    [[ -f "$BUA_ANDROID_VARIANT_FILE" ]] || return 1

    python3 - "$BUA_ANDROID_VARIANT_FILE" <<'PYBUAANDROIDSTATE'
import json
import sys

try:
    with open(sys.argv[1]) as f:
        data = json.load(f)

    variant = str(
        data.get("variant_id") or ""
    ).strip()

    if variant:
        print(variant)

except Exception:
    pass
PYBUAANDROIDSTATE
}


bua_android_save_variant() {
    local variant="$1"
    local values
    local version
    local url

    values="$(
        bua_android_variant_metadata "$variant"
    )" || return 1

    version="$(
        printf '%s\n' "$values" |
            sed -n '1p'
    )"

    url="$(
        printf '%s\n' "$values" |
            sed -n '2p'
    )"

    mkdir -p "$BUA_ANDROID_STATE_DIR"

    python3 - \
        "$BUA_ANDROID_VARIANT_FILE" \
        "$variant" \
        "$version" \
        "$url" <<'PYBUAANDROIDSAVE'
import json
import os
import sys

path, variant, version, url = sys.argv[1:5]

data = {
    "variant_id": variant,
    "app_version": version,
    "source_url": url,
}

tmp = path + ".tmp"

with open(tmp, "w") as f:
    json.dump(
        data,
        f,
        indent=2,
        sort_keys=True,
    )
    f.write("\n")

os.replace(
    tmp,
    path,
)
PYBUAANDROIDSAVE
}


if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    variant="${BUA_INSTALLED_VARIANT:-}"

    if [[ -z "$variant" ]]; then
        variant="$(
            bua_android_read_saved_variant
        )"
    fi

    if [[ -z "$variant" ]]; then
        echo "Android installed variant is unknown." >&2
        exit 2
    fi

    bua_android_register_variant "$variant"
    exit $?
fi

# ===== end BUA Android/BlissOS variant registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
