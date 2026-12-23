#!/bin/bash
# Uninstaller for Emuendo, installed by emuendo.sh.
# Removes the Ports launcher, its controller file, logo and gamelist entry, and the saved setup.
# Keeps your invite code and the online setup of Ryujinx: to undo that too, first open
# Ports > Emuendo and choose "Remove Emuendo". Google Chrome is its own add-on and is kept.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Emuendo..."
    bua_stop "/userdata/system/add-ons/emuendo/"
    bua_remove_game "${BUA_PORTS_DIR}/Emuendo.sh" "emuendo-logo.png"
    rm -rf "/userdata/system/add-ons/emuendo"
    rm -f "/userdata/system/logs/emuendo.log"
    bua_reload_games
    echo "Emuendo uninstalled. Your invite code and Ryujinx's online setup were kept (Ports > Emuendo > Remove Emuendo undoes that, before uninstalling). Google Chrome was kept."
}

main "$@"
