#!/bin/bash
# Uninstaller for Endless Sky, installed by endlesssky.sh.
# Removes the AppImage, the Ports launcher, logo and gamelist entry, and the
# log.
# Asks before deleting your settings and saves: No keeps them,
# and a reinstall picks them up again. With --ignore-warning they are
# deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_NAME="Endless Sky"

ADDONS_DIR="/userdata/system/add-ons"
PORTS_DIR="/userdata/roms/ports"
LOGS_DIR="/userdata/system/logs"
GAME_LIST="/userdata/roms/ports/gamelist.xml"
APP_DIR="${ADDONS_DIR}/endless-sky"
PORT_SCRIPT="${PORTS_DIR}/EndlessSky.sh"
LOGO_PATH="${PORTS_DIR}/images/endlessskylogo.png"
LOG_FILE="${LOGS_DIR}/endless-sky.log"

main() {
    bua_uninstall_args "$@"
    echo "Removing ${APP_NAME}..."

    # ES keeps a played game's stats (playcount, lastplayed) in memory and
    # writes them back to gamelist.xml on the next reload, which brings back
    # the entry removed below. Removing the game through ES first, while its
    # launcher still exists, drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>${PORT_SCRIPT}</path></game></gameList>" >/dev/null 2>&1

    bua_remove_program_files "${APP_DIR}" endless-sky-config
    rm -f "${PORT_SCRIPT}" "${LOGO_PATH}" "${LOG_FILE}"

    # Launchers from before the HOME change kept saves in / (RAM, gone at the
    # next reboot anyway)
    rm -rf "/.local/share/endless-sky"

    bua_ask_data "${APP_NAME}" "${APP_NAME} settings and saves" \
        "${APP_DIR}/endless-sky-config" "/userdata/system/.local/share/endless-sky"
    bua_remove_empty_dirs "${APP_DIR}"

    # The launcher links ${HOME}/.config/endless-sky to the config folder in
    # the add-on folder. Only remove a link that points there.
    local link
    for link in "/.config/endless-sky" "/userdata/system/.config/endless-sky"; do
        if [ "$(readlink "${link}")" = "${APP_DIR}/endless-sky-config" ]; then
            rm -f "${link}"
        fi
    done

    if [ -f "${GAME_LIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./EndlessSky.sh']" "${GAME_LIST}" > "${GAME_LIST}.tmp" \
            && mv "${GAME_LIST}.tmp" "${GAME_LIST}"
    fi
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "${APP_NAME} has been removed."
}

main "$@"
