#!/bin/bash
# Uninstaller for OpenRGB, installed by openrgb.sh.
# Removes /userdata/system/add-ons/openrgb and /userdata/system/configs/openrgb (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.
# Keeps your OpenRGB profiles and settings (/userdata/system/.config/OpenRGB),
# so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/openrgb"
CONFIG_DIR="/userdata/system/configs/openrgb"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling OpenRGB..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "OpenRGB.desktop"
    bua_remove_desktop_entry "openrgb.desktop"
    bua_remove_boot_line "/userdata/system/configs/openrgb/restore_desktop_entry.sh"
    rm -rf "${APP_DIR:?}" "${CONFIG_DIR:?}"

    echo "OpenRGB uninstalled."
    bua_kept "OpenRGB profiles and settings" "/userdata/system/.config/OpenRGB"
}

main "$@"
