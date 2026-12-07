#!/bin/bash
# Uninstaller for Clone Hero, installed by clonehero.sh.
# Removes the game and its launcher from /userdata/system/add-ons/clonehero,
# the F1 Applications entry and its custom.sh line, and the Ports launcher,
# logo and gamelist entry.
# Keeps your songs, scores and settings (the home, config and roms folders in
# /userdata/system/add-ons/clonehero), so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/clonehero"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Clone Hero..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/CloneHero.sh" "CloneHero_Logo.png"
    bua_remove_desktop_entry "clonehero.desktop"
    bua_remove_boot_line "${APP_DIR}/extra/startup"

    # Everything but the folders the game keeps your data in
    local entry
    for entry in "${APP_DIR}"/* "${APP_DIR}"/.[!.]*; do
        [ -e "${entry}" ] || continue
        case "${entry##*/}" in
            home|config|roms) ;;
            *) rm -rf "${entry:?}" ;;
        esac
    done
    bua_remove_empty_dirs "${APP_DIR}/roms" "${APP_DIR}/config" "${APP_DIR}/home" "${APP_DIR}"
    bua_reload_games

    echo "Clone Hero uninstalled."
    bua_kept "Clone Hero songs, scores and settings" "${APP_DIR}"
}

main "$@"
