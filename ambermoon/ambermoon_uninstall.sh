#!/bin/bash
# Uninstaller for Ambermoon, installed by ambermoon.sh.
# Removes the game (/userdata/system/add-ons/ambermoon), its Ports launcher,
# logo and gamelist entry.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/ambermoon"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Ambermoon..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/Ambermoon.sh" "ambermoon-logo.png"
    rm -rf "${APP_DIR:?}"
    bua_reload_games

    echo "Ambermoon uninstalled."
}

main "$@"
