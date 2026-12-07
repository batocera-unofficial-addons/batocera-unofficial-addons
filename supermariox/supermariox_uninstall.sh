#!/bin/bash
# Uninstaller for Super Mario X, installed by supermariox.sh.
# Removes the game (/userdata/system/add-ons/mariox), its Ports launcher,
# logo and gamelist entry, and its log.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/mariox"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Super Mario X..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/SuperMarioX.sh" "supermariox-logo.png"
    rm -rf "${APP_DIR:?}"
    rm -f "/userdata/logs/SuperMarioX.log"
    bua_reload_games

    echo "Super Mario X uninstalled."
}

main "$@"
