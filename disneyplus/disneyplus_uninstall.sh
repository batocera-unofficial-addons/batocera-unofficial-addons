#!/bin/bash
# Uninstaller for Disney Plus, installed by disneyplus.sh.
# Disney Plus is a Ports launcher that opens the site in Google Chrome. Removes the
# launcher, its key mapping, logo and gamelist entry.
# Keeps Google Chrome, which is its own add-on, with your logins.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Disney Plus..."

    bua_remove_game "${BUA_PORTS_DIR}/DisneyPlus.sh" "disneyplus-logo.png"
    bua_reload_games

    echo "Disney Plus uninstalled. Google Chrome was kept."
}

main "$@"
