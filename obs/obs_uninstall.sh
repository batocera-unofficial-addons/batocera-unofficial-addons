#!/bin/bash
# Uninstaller for OBS, installed by obs.sh.
# Removes /userdata/system/add-ons/obs and /userdata/system/configs/obs (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.
# Keeps your OBS settings and scenes (/userdata/system/.config/obs-studio),
# so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/obs"
CONFIG_DIR="/userdata/system/configs/obs"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling OBS..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "obs.desktop"
    bua_remove_boot_line "/userdata/system/configs/obs/restore_desktop_entry.sh"
    rm -rf "${APP_DIR:?}" "${CONFIG_DIR:?}"

    echo "OBS uninstalled."
    bua_kept "OBS settings and scenes" "/userdata/system/.config/obs-studio"
}

main "$@"
