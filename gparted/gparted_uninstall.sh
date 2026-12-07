#!/bin/bash
# Uninstaller for GParted, installed by gparted.sh.
# Removes /userdata/system/add-ons/gparted and /userdata/system/configs/gparted (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/gparted"
CONFIG_DIR="/userdata/system/configs/gparted"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling GParted..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "gparted.desktop"
    bua_remove_boot_line "/userdata/system/configs/gparted/restore_desktop_entry.sh"
    rm -rf "${APP_DIR:?}" "${CONFIG_DIR:?}"

    echo "GParted uninstalled."
}

main "$@"
