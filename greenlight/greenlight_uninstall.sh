#!/bin/bash
# Uninstaller for Greenlight, installed by greenlight.sh.
# Removes the AppImage and icon, the F1 Applications entry with its restore
# script and custom.sh line, the Ports launcher, logo and gamelist entry, and
# the log.
# Keeps your Xbox login and settings (the rest of
# /userdata/system/add-ons/greenlight, Greenlight's home folder), so a
# reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/greenlight"
CONFIG_DIR="/userdata/system/configs/greenlight"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Greenlight..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/Greenlight.sh" "greenlight.png"
    bua_remove_desktop_entry "Greenlight.desktop"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    rm -rf "${CONFIG_DIR:?}" "${APP_DIR:?}/extra" "${APP_DIR:?}/temp"
    rm -f "${APP_DIR}/greenlight.AppImage" /userdata/system/logs/greenlight.log
    bua_remove_empty_dirs "${APP_DIR}"
    bua_reload_games

    echo "Greenlight uninstalled."
    bua_kept "Greenlight login and settings" "${APP_DIR}"
}

main "$@"
