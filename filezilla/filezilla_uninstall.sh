#!/bin/bash
# Uninstaller for FileZilla, installed by filezilla.sh.
# Removes /userdata/system/add-ons/filezilla and /userdata/system/configs/filezilla (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.
# Keeps your FileZilla settings and saved sites (/userdata/system/.config/filezilla),
# so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/filezilla"
CONFIG_DIR="/userdata/system/configs/filezilla"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling FileZilla..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "FileZilla.desktop"
    bua_remove_boot_line "/userdata/system/configs/filezilla/restore_desktop_entry.sh"
    rm -rf "${APP_DIR:?}" "${CONFIG_DIR:?}"

    echo "FileZilla uninstalled."
    bua_kept "FileZilla settings and saved sites" "/userdata/system/.config/filezilla"
}

main "$@"
