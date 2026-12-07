#!/bin/bash
# Uninstaller for CS Portable, installed by csportable.sh.
# Removes the game (/userdata/system/add-ons/csportable), its Ports launcher,
# logo and gamelist entry.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/csportable"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling CS Portable..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/CSPortable.sh" "cs-portable-logo.jpg"
    rm -rf "${APP_DIR:?}"
    bua_reload_games

    echo "CS Portable uninstalled."
}

main "$@"
