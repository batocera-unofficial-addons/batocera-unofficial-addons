#!/bin/bash

# ===== BUA Flathub registration adapter =====

bua_flathub_identity() {
    local app_id="io.github.input_leap.input-leap"
    local info=""
    local branch=""
    local commit=""

    # Prefer the system remote because several BUA Flatpaks are
    # installed system-wide. Fall back to the user remote for
    # user-scoped installers such as Everest and Itch.io.
    if info="$(
        flatpak remote-info \
            --system \
            flathub \
            "$app_id" \
            2>/dev/null
    )"; then
        :
    elif info="$(
        flatpak remote-info \
            --user \
            flathub \
            "$app_id" \
            2>/dev/null
    )"; then
        :
    else
        echo "Unable to query Flathub metadata for $app_id" >&2
        return 1
    fi

    branch="$(
        printf '%s\n' "$info" |
            sed -n 's/^[[:space:]]*Branch:[[:space:]]*//p' |
            head -1
    )"

    commit="$(
        printf '%s\n' "$info" |
            sed -n 's/^[[:space:]]*Commit:[[:space:]]*//p' |
            head -1
    )"

    if [[ -z "$branch" ]]; then
        branch="stable"
    fi

    if [[ -z "$commit" ]]; then
        echo "Flathub commit unavailable for $app_id" >&2
        return 1
    fi

    printf '%s\n' \
        "rolling" \
        "flathub:${app_id}:${branch}:${commit}"
}


if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    if ! declare -F bua_register >/dev/null 2>&1; then
        echo "BUA registration helper unavailable." >&2
        exit 1
    fi

    values="$(
        bua_flathub_identity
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
        "flathub" \
        "Flathub" \
        "io.github.input_leap.input-leap" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity"

    exit $?
fi

# ===== end BUA Flathub registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
