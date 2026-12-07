#!/bin/bash
# Uninstaller for Parsec, installed by parsec.sh.
# Removes the Parsec Flatpak and its hidden entry in Batocera's flatpak
# system, BUA's launcher (/userdata/system/add-ons/parsec), the Ports
# launcher, logo and gamelist entry, and its logs.
# Asks before deleting your Parsec login and settings
# (/userdata/saves/flatpak/data/.var/app/com.parsecgaming.parsec); No keeps them. With
# --ignore-warning they are deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_ID="com.parsecgaming.parsec"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Parsec..."

    bua_stop "${APP_ID}"
    bua_remove_game "${BUA_PORTS_DIR}/Parsec.sh" "parsec.png"
    bua_remove_flatpak "${APP_ID}" "your Parsec login and settings" "Parsec Cloud, Inc..flatpak"
    rm -rf /userdata/system/add-ons/parsec
    rm -f /userdata/system/logs/parsec_env.txt /userdata/system/logs/parsec_debug.txt
    bua_reload_games

    echo "Parsec uninstalled."
    bua_kept "Parsec login and settings" "${BUA_FLATPAK_DATA}/${APP_ID}"
}

main "$@"
