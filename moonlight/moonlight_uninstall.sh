#!/bin/bash
# Uninstaller for Moonlight, installed by moonlight.sh.
# Removes the AppImage, the Ports launcher, logo and gamelist entry, and the
# log.
# Keeps your paired hosts and settings (moonlight-config and .config in
# /userdata/system/add-ons/moonlight), so a reinstall doesn't need pairing
# again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/moonlight"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Moonlight..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/Moonlight.sh" "moonlightlogo.png"
    rm -f "${APP_DIR}/moonlight.AppImage" /userdata/system/logs/moonlight.log
    bua_remove_empty_dirs "${APP_DIR}"
    bua_reload_games

    echo "Moonlight uninstalled."
    bua_kept "Moonlight paired hosts and settings" "${APP_DIR}"
}

main "$@"
