#!/bin/bash
# Uninstaller for Vesktop, installed by vesktop.sh.
# Removes the AppImage and icon, the Ports launcher, keys, logo and gamelist
# entry, the desktop entry and its persistent copy, the restore script and
# its custom.sh line, and the log the launcher creates.
# Asks before deleting your Discord login and settings: No keeps them,
# and a reinstall picks them up again. With --ignore-warning they are
# deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

INSTALL_DIR="/userdata/system/add-ons/vesktop"
DESKTOP_FILE="/usr/share/applications/Vesktop.desktop"
custom_startup="/userdata/system/custom.sh"
log_file="/userdata/system/logs/vesktop.log"
PORTS_DIR="/userdata/roms/ports"
GAME_LIST="${PORTS_DIR}/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/Vesktop.sh"

main() {
    bua_uninstall_args "$@"
    echo "Removing Vesktop..."

    # ES keeps a played game's stats (playcount, lastplayed) in memory and
    # writes them back to gamelist.xml on the next reload, which brings back
    # the entry removed below. Removing the game through ES first, while its
    # launcher still exists, drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>${PORT_SCRIPT}</path></game></gameList>" >/dev/null 2>&1

    if [ -f "${custom_startup}" ]; then
        # Written back in place, not with sed -i: custom.sh may be a link to custom_service
        sed "\|/userdata/system/configs/vesktop/restore_desktop_entry.sh|d" "${custom_startup}" > "${custom_startup}.tmp" && cat "${custom_startup}.tmp" > "${custom_startup}"; rm -f "${custom_startup}.tmp"
    fi

    rm -f "${DESKTOP_FILE}"
    bua_remove_program_files "${INSTALL_DIR}"
    rm -rf "/userdata/system/configs/vesktop"
    rm -f "${PORT_SCRIPT}" "${PORT_SCRIPT}.keys" "${PORTS_DIR}/images/vesktoplogo.png"
    rm -f "${log_file}"

    # Launchers from before the HOME change kept them in / (RAM, gone at the
    # next reboot anyway)
    rm -rf "/.config/vesktop"

    if [ -f "${GAME_LIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./Vesktop.sh']" "${GAME_LIST}" > "${GAME_LIST}.tmp" \
            && mv "${GAME_LIST}.tmp" "${GAME_LIST}"
    fi
    bua_ask_data "Vesktop" "Vesktop Discord login and settings" "${INSTALL_DIR}" "/userdata/system/.config/vesktop"
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "Vesktop has been removed."
}

main "$@"
