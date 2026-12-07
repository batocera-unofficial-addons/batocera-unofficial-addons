#!/bin/bash
# Uninstaller for PeaZip, installed by peazip.sh.
# Removes /userdata/system/add-ons/peazip and /userdata/system/configs/peazip (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.
# Keeps your PeaZip settings (/userdata/system/.config/peazip),
# so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/peazip"
CONFIG_DIR="/userdata/system/configs/peazip"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling PeaZip..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "PeaZip.desktop"
    bua_remove_boot_line "/userdata/system/configs/peazip/restore_desktop_entry.sh"
    rm -rf "${APP_DIR:?}" "${CONFIG_DIR:?}"

    echo "PeaZip uninstalled."
    bua_kept "PeaZip settings" "/userdata/system/.config/peazip"
}

main "$@"
