#!/bin/bash
# Uninstaller for Super Mario X, installed by supermariox.sh.
# Removes the game, its Ports launcher, logo, log and gamelist entry. Your
# saves, settings and episodes (settings and worlds in
# /userdata/system/add-ons/mariox) are kept unless you say Yes when asked;
# with --ignore-warning they are deleted without asking.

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
    bua_remove_program_files "${APP_DIR}" settings worlds
    bua_ask_data "Super Mario X" "Super Mario X saves, settings and episodes" "${APP_DIR}"
    rm -f "/userdata/logs/SuperMarioX.log"
    bua_reload_games

    echo "Super Mario X uninstalled."
}

main "$@"
