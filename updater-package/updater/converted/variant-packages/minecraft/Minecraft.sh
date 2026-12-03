#!/bin/bash

# ===== BUA Minecraft variant-aware registration adapter =====

bua_minecraft_identity() {
    local variant="$1"

    case "$variant" in

        minecraft-lunar)
            values="$(
                python3 \
                  /userdata/system/add-ons/bua/updater/catalog/minecraft_lunar_identity.py
            )" || return 1

            version="$(
                printf '%s\n' "$values" |
                    sed -n '1p'
            )"

            identity="$(
                printf '%s\n' "$values" |
                    sed -n '2p'
            )"

            printf '%s\n' \
                "$version" \
                "$identity" \
                "vendor_api" \
                "Lunar Client" \
                "api.lunarclientprod.com"
            ;;

        minecraft-eaglercraft)
            values="$(
                python3 \
                  /userdata/system/add-ons/bua/updater/catalog/integration_artifact_identity.py \
                  /userdata/system/add-ons/bua/updater/catalog/global/integration-configs/minecraft-eaglercraft.json
            )" || return 1

            printf '%s\n' \
                "$(printf '%s\n' "$values" | sed -n '1p')" \
                "$(printf '%s\n' "$values" | sed -n '2p')" \
                "integration_asset" \
                "BUA" \
                "minecraft-eaglercraft"
            ;;

        minecraft-java-controller)
            values="$(
                python3 \
                  /userdata/system/add-ons/bua/updater/catalog/integration_artifact_identity.py \
                  /userdata/system/add-ons/bua/updater/catalog/global/integration-configs/minecraft-java-controller.json
            )" || return 1

            printf '%s\n' \
                "$(printf '%s\n' "$values" | sed -n '1p')" \
                "$(printf '%s\n' "$values" | sed -n '2p')" \
                "integration_asset" \
                "BUA" \
                "minecraft-java-controller"
            ;;

        minecraft-bedrock)
            values="$(
                python3 \
                  /userdata/system/add-ons/bua/updater/catalog/minecraft_bedrock_identity.py
            )" || return 1

            printf '%s\n' \
                "$(printf '%s\n' "$values" | sed -n '1p')" \
                "$(printf '%s\n' "$values" | sed -n '2p')" \
                "github_release" \
                "minecraft-linux" \
                "appimage-builder"
            ;;

        *)
            echo \
              "Minecraft variant is unknown; refusing to guess." \
              >&2
            return 2
            ;;
    esac
}


bua_minecraft_register_variant() {
    local variant="$1"

    if ! declare -F bua_register >/dev/null 2>&1; then
        return 0
    fi

    values="$(
        bua_minecraft_identity "$variant"
    )" || return $?

    version="$(
        printf '%s\n' "$values" |
            sed -n '1p'
    )"

    identity="$(
        printf '%s\n' "$values" |
            sed -n '2p'
    )"

    upstream_type="$(
        printf '%s\n' "$values" |
            sed -n '3p'
    )"

    owner="$(
        printf '%s\n' "$values" |
            sed -n '4p'
    )"

    repo="$(
        printf '%s\n' "$values" |
            sed -n '5p'
    )"

    bua_register \
        "$version" \
        "$upstream_type" \
        "$owner" \
        "$repo" \
        "custom" \
        "" \
        "" \
        "" \
        "$identity" \
        "$variant"
}


if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then
    variant="${BUA_INSTALLED_VARIANT:-}"

    if [ -z "$variant" ]; then
        echo \
          "Minecraft installed variant is unknown; no update comparison performed." \
          >&2
        exit 2
    fi

    bua_minecraft_register_variant \
        "$variant"

    exit $?
fi

# ===== end BUA Minecraft variant-aware registration adapter =====

# BUA_ADAPTER_ONLY_V1: this file is a registration adapter only. The
# updater runs it with BUA_REGISTRATION_ONLY=1, which exits above. It
# used to carry a copy of the app's installer, frozen when the package
# was built; installs now always run the app's current installer.
echo "BUA updater: this is a registration adapter, not an installer." >&2
exit 1
