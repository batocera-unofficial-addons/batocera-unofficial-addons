#!/bin/bash
# Uninstaller for SPELUNKR, installed by spelunkr.sh.
# Removes SPELUNKR for PC and its bundled libraries, the Ports launcher, its
# key mapping, logo and gamelist entry, the desktop entry and its boot-time
# restore (script and custom.sh line), and the log.
# The launcher sets HOME to ${APP_DIR}/home, where the app keeps its
# settings, favorites, profiles and screenshots. It asks before deleting
# them (No keeps them, and a reinstall picks them up again). With
# --ignore-warning they are deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/spelunkr"
CONFIG_DIR="/userdata/system/configs/spelunkr"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling SPELUNKR..."

    bua_stop "${BUA_PORTS_DIR}/Spelunkr.sh" "${APP_DIR}/spelunkr"
    bua_remove_game "${BUA_PORTS_DIR}/Spelunkr.sh" "spelunkr-logo.png"

    # Program files only; the settings in home/ are asked about below
    rm -f "${APP_DIR}/spelunkr" "${APP_DIR}/LICENSE" "${APP_DIR}/THIRD_PARTY.md"
    rm -rf "${APP_DIR:?}/assets" "${APP_DIR:?}/bundled-libs" "${APP_DIR:?}/lib"
    rm -f /userdata/system/logs/spelunkr.log

    bua_remove_desktop_entry Spelunkr.desktop \
        "${CONFIG_DIR}/Spelunkr.desktop" "${CONFIG_DIR}/icon.png" "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_empty_dirs "${CONFIG_DIR}" "${APP_DIR}"

    if [ -d "${APP_DIR}" ] && bua_ask "SPELUNKR" \
        "Also delete your SPELUNKR settings, favorites and screenshots?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi
    bua_reload_games

    echo "SPELUNKR uninstalled."
    bua_kept "SPELUNKR settings, favorites and screenshots" "${APP_DIR}"
}

main "$@"
