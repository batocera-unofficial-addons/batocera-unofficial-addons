#!/bin/bash
# Uninstaller for EGGNOGG+, installed by eggnoggplus.sh.
# Removes the game folder, the Ports launcher, logo and gamelist entry, and
# asks before deleting the settings the game writes on first run (No keeps
# them, and a reinstall picks them up again; with --ignore-warning they are
# deleted without asking).

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_NAME="EGGNOGG+"

ADDONS_DIR="/userdata/system/add-ons"
PORTS_DIR="/userdata/roms/ports"
GAME_LIST="/userdata/roms/ports/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/${APP_NAME}.sh"
# The installer takes the extension from LOGO_URL, which ends in .png.
LOGO_PATH="${PORTS_DIR}/images/${APP_NAME,,}-logo.png"

main() {
    bua_uninstall_args "$@"
    echo "Removing ${APP_NAME}..."

    # ES keeps a played game's stats (playcount, lastplayed) in memory and
    # writes them back to gamelist.xml on the next reload, which brings back
    # the entry removed below. Removing the game through ES first, while its
    # launcher still exists, drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>${PORT_SCRIPT}</path></game></gameList>" >/dev/null 2>&1

    rm -rf "${ADDONS_DIR:?}/${APP_NAME,,}"
    rm -f "${PORT_SCRIPT}" "${LOGO_PATH}"

    # .madgarden is the developer's folder, shared by their other games, so it
    # is only removed when nothing else is left in it. Launchers from before
    # the HOME change kept the settings in / (RAM, gone at the next reboot
    # anyway).
    rm -rf "/.madgarden/eggnoggplus"
    bua_remove_empty_dirs "/.madgarden"

    if [ -f "${GAME_LIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./${APP_NAME}.sh']" "${GAME_LIST}" > "${GAME_LIST}.tmp" \
            && mv "${GAME_LIST}.tmp" "${GAME_LIST}"
    fi
    bua_ask_data "${APP_NAME}" "${APP_NAME} settings" "/userdata/system/.madgarden/eggnoggplus"
    bua_remove_empty_dirs "/userdata/system/.madgarden"
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "${APP_NAME} has been removed."
}

main "$@"
