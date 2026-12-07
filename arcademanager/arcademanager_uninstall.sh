#!/bin/bash
# Uninstaller for Arcade Manager, installed by arcademanager.sh.
# Removes /userdata/system/add-ons/arcademanager and /userdata/system/configs/arcademanager (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.
# Keeps your Arcade Manager settings (/userdata/system/.config/ArcadeManager),
# so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/arcademanager"
CONFIG_DIR="/userdata/system/configs/arcademanager"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Arcade Manager..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "arcademanager.desktop"
    bua_remove_boot_line "/userdata/system/configs/arcademanager/restore_desktop_entry.sh"
    rm -rf "${APP_DIR:?}" "${CONFIG_DIR:?}"

    echo "Arcade Manager uninstalled."
    bua_kept "Arcade Manager settings" "/userdata/system/.config/ArcadeManager"
}

main "$@"
