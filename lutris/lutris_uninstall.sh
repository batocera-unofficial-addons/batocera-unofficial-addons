#!/bin/bash
# Uninstaller for Lutris, installed by lutris.sh.
# Removes the Lutris program and launcher from
# /userdata/system/add-ons/lutris, the F1 Applications entry with its restore
# script and custom.sh line, and the Ports launcher, key mapping, logo and
# gamelist entry.
# Keeps your games, runners and Lutris settings (Lutris keeps them in its
# home folder), so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/lutris"
CONFIG_DIR="/userdata/system/configs/lutris"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Lutris..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/Lutris.sh" "lutrislogo.jpg"
    bua_remove_desktop_entry "Lutris.desktop"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    rm -rf "${CONFIG_DIR:?}" "${APP_DIR:?}/extra"
    rm -f "${APP_DIR}/lutris" "${APP_DIR}/Launcher" "${APP_DIR}"/lutris_part_* "${APP_DIR}/lutris.tar.xz"
    bua_remove_empty_dirs "${APP_DIR}"
    bua_reload_games

    echo "Lutris uninstalled."
    bua_kept "Lutris games, runners and settings" "${APP_DIR}" \
        /userdata/system/.local/share/lutris /userdata/system/.config/lutris /userdata/system/Games
}

main "$@"
