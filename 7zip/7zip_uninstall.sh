#!/bin/bash
# Uninstaller for 7-Zip, installed by 7zip.sh.
# Removes /userdata/system/add-ons/7zip (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/7zip"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling 7-Zip..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "7zip.desktop"
    bua_remove_boot_line "/userdata/system/add-ons/7zip/extra/startup.sh"
    rm -rf "${APP_DIR:?}"

    echo "7-Zip uninstalled."
}

main "$@"
