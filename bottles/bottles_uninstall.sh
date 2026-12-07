#!/bin/bash
# Uninstaller for Bottles, installed by bottles.sh.
# Removes the Bottles Flatpak and its hidden entry in Batocera's flatpak
# system, the icon, the F1 Applications entry with its restore script and
# custom.sh line.
# Asks before deleting your bottles (the Windows programs and their settings
# in /userdata/saves/flatpak/data/.var/app/com.usebottles.bottles); No keeps them, so a
# reinstall finds them again. With --ignore-warning they are deleted without
# asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_ID="com.usebottles.bottles"
CONFIG_DIR="/userdata/system/configs/bottles"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Bottles..."

    bua_stop "${APP_ID}"
    bua_remove_flatpak "${APP_ID}" "your bottles (Windows programs and their settings)" "The Bottles Contributors.flatpak"
    bua_remove_desktop_entry "bottles.desktop"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    rm -rf "${CONFIG_DIR:?}" /userdata/system/add-ons/bottles
    bua_reload_games

    echo "Bottles uninstalled."
    bua_kept "bottles" "${BUA_FLATPAK_DATA}/${APP_ID}"
}

main "$@"
