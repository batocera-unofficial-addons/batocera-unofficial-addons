#!/bin/bash

# ===== BUA Switch registration adapter =====

if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    values="$(
        python3 "/userdata/system/add-ons/bua/updater/catalog/switch_identity.py"
    )" || exit 1

    version="$(
        printf '%s\n' "$values" |
            sed -n '1p'
    )"

    identity="$(
        printf '%s\n' "$values" |
            sed -n '2p'
    )"

    owner="$(
        printf '%s\n' "$values" |
            sed -n '3p'
    )"

    repo="$(
        printf '%s\n' "$values" |
            sed -n '4p'
    )"

    components_json="$(
        printf '%s\n' "$values" |
            sed -n '5p'
    )"

    if [[ -z "$components_json" ]]; then
        echo "Unable to resolve Switch component metadata." >&2
        exit 1
    fi

    bua_register \
        "$version" \
        "multi_parent" \
        "$owner" \
        "$repo" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity" \
        "" \
        "" \
        "" \
        "multi_component" \
        "/userdata/system/switch/appimages" \
        "" \
        "" \
        "" \
        "" \
        "$components_json"

    exit $?
fi

# ===== end BUA Switch registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
