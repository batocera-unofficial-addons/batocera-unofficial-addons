#!/bin/bash
# Uninstaller for UltraStar Deluxe, installed by usdeluxe.sh.
# Removes the AppImage, the Ports launcher, logo and gamelist entry, and the
# log the launcher creates.
# Asks before deleting your settings, scores and songs: No keeps them,
# and a reinstall picks them up again. With --ignore-warning they are
# deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_NAME="UltraStarDeluxe"

ADDONS_DIR="/userdata/system/add-ons"
PORTS_DIR="/userdata/roms/ports"
LOGS_DIR="/userdata/system/logs"
GAME_LIST="/userdata/roms/ports/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/${APP_NAME}.sh"
LOGO_PATH="${PORTS_DIR}/images/${APP_NAME,,}-logo.jpg"

main() {
    bua_uninstall_args "$@"
    echo "Removing ${APP_NAME}..."

    # ES keeps a played game's stats (playcount, lastplayed) in memory and
    # writes them back to gamelist.xml on the next reload, which brings back
    # the entry removed below. Removing the game through ES first, while its
    # launcher still exists, drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>${PORT_SCRIPT}</path></game></gameList>" >/dev/null 2>&1

    bua_remove_program_files "${ADDONS_DIR}/${APP_NAME,,}"
    rm -f "${PORT_SCRIPT}" "${LOGO_PATH}"
    rm -f "${LOGS_DIR}/${APP_NAME,,}.log"

    # The game keeps its settings, scores and songs in .ultrastardx in root's
    # home folder, /userdata/system, even though the launcher sets HOME to the
    # add-on folder.
    bua_ask_data "UltraStar Deluxe" "UltraStar Deluxe settings, scores and songs" \
        "/userdata/system/.ultrastardx" "${ADDONS_DIR}/${APP_NAME,,}"

    if [ -f "${GAME_LIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./${APP_NAME}.sh']" "${GAME_LIST}" > "${GAME_LIST}.tmp" \
            && mv "${GAME_LIST}.tmp" "${GAME_LIST}"
    fi
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "${APP_NAME} has been removed."
}

main "$@"
