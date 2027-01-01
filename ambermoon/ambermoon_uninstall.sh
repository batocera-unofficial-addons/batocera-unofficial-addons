#!/bin/bash
# Uninstaller for Ambermoon, installed by ambermoon.sh.
# Removes the game, its Ports launcher, logo and gamelist entry. Your saves,
# settings and screenshots (in /userdata/system/add-ons/ambermoon) are kept
# unless you say Yes when asked; with --ignore-warning they are deleted
# without asking.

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
    bua_remove_program_files "${APP_DIR}" ambermoon.cfg Saves SavesRemake Screenshots
    # Where the game unpacks its own .NET files
    rm -rf /userdata/system/.net/Ambermoon.net
    bua_remove_empty_dirs /userdata/system/.net
    # The settings file alone isn't worth a question
    [ -d "${APP_DIR}/Saves" ] || [ -d "${APP_DIR}/SavesRemake" ] || rm -f "${APP_DIR}/ambermoon.cfg"
    bua_ask_data "Ambermoon" "Ambermoon saves, settings and screenshots" "${APP_DIR}"
    bua_reload_games

    echo "Ambermoon uninstalled."
}

main "$@"
