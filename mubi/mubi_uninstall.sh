#!/bin/bash
# Uninstaller for Mubi, installed by mubi.sh.
# Mubi is a Ports launcher that opens the site in Google Chrome. Removes the
# launcher, its key mapping, logo and gamelist entry.
# Keeps Google Chrome, which is its own add-on, with your logins.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Mubi..."

    bua_remove_game "${BUA_PORTS_DIR}/Mubi.sh" "mubi-logo.jpg"
    bua_reload_games

    echo "Mubi uninstalled. Google Chrome was kept."
}

main "$@"
