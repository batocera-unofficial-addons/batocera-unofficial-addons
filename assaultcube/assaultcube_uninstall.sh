#!/bin/bash
# Uninstaller for AssaultCube, installed by assaultcube.sh.
# Removes the game (/userdata/system/add-ons/assaultcube), its Ports launcher,
# logo and gamelist entry.
# Asks before deleting your settings and saves: No keeps them,
# and a reinstall picks them up again. With --ignore-warning they are
# deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/assaultcube"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling AssaultCube..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/AssaultCube.sh" "assaultcube-logo.png"
    rm -rf "${APP_DIR:?}"
    # Launchers from before the HOME change kept them in / (RAM, gone at the
    # next reboot anyway)
    rm -rf /.assaultcube*
    bua_ask_data "AssaultCube" "AssaultCube settings and saves" /userdata/system/.assaultcube*
    bua_reload_games

    echo "AssaultCube uninstalled."
}

main "$@"
