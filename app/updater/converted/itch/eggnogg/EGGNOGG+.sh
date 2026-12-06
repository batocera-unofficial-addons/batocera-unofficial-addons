#!/bin/bash

# ===== BUA EGGNOGG+ itch.io registration adapter =====

bua_eggnogg_identity() {
    python3 <<'PYBUAEGG'
import hashlib
import html
import re
import urllib.request

url = "https://madgarden.itch.io/eggnogg"

request = urllib.request.Request(
    url,
    headers={
        "User-Agent": "Mozilla/5.0 BUA-Updater",
        "Cache-Control": "no-cache",
    },
)

with urllib.request.urlopen(
    request,
    timeout=25,
) as response:
    text = response.read().decode(
        "utf-8",
        errors="replace",
    )

text = html.unescape(text)

updated_patterns = [
    re.compile(
        r'Updated[^0-9]+'
        r'([0-9]{1,2}\s+[A-Za-z]+\s+[0-9]{4}\s*@\s*'
        r'[0-9]{1,2}:[0-9]{2}\s*UTC)',
        re.I | re.S,
    ),
    re.compile(
        r'Updated\s+[^<\n]*\('
        r'([^)]+UTC)'
        r'\)',
        re.I,
    ),
]

updated = None

for pattern in updated_patterns:
    match = pattern.search(text)

    if match:
        updated = match.group(1).strip()
        break

if not updated:
    raise SystemExit(
        "Unable to determine EGGNOGG+ itch update timestamp"
    )

linux_match = re.search(
    r'EGGNOGG\+\s+Linux'
    r'.{0,200}?'
    r'([0-9]+(?:\.[0-9]+)?\s*'
    r'(?:kB|KB|MB|MiB))',
    text,
    re.I | re.S,
)

linux_size = (
    linux_match.group(1).strip()
    if linux_match
    else "unknown"
)

payload = "\n".join(
    [
        updated,
        "EGGNOGG+ Linux",
        linux_size,
    ]
).encode("utf-8")

digest = hashlib.sha256(
    payload
).hexdigest()

print("rolling")
print(
    "itch-eggnogg:"
    + digest
)
PYBUAEGG
}


if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    values="$(
        bua_eggnogg_identity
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
        "itch_web" \
        "Madgarden" \
        "EGGNOGG+" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity"

    exit $?
fi

# ===== end BUA EGGNOGG+ itch.io registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
