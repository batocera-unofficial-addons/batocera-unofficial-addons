#!/bin/bash
# Uninstaller for Greenlight on arm64, installed by greenlight_arm64.sh.
# Removes /userdata/system/add-ons/greenlight (the app and its login: the
# installer starts that folder afresh on every install, so there is nothing a
# reinstall could pick up), the desktop entry and its custom.sh line, and the
# Ports launcher, logo and gamelist entry.

APP_DIR="/userdata/system/add-ons/greenlight"
STARTUP="${APP_DIR}/extra/startup"
PORTS_DIR="/userdata/roms/ports"
GAMELIST="${PORTS_DIR}/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/Greenlight.sh"

main() {
    echo "Uninstalling Greenlight..."

    pkill -f "${APP_DIR}/" 2>/dev/null

    # ES keeps a played game's stats in memory and writes them back to
    # gamelist.xml on the next reload, which brings back the entry removed
    # below. Removing the game through ES first drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>${PORT_SCRIPT}</path></game></gameList>" >/dev/null 2>&1

    rm -rf "${APP_DIR:?}"
    rm -f /usr/share/applications/greenlight.desktop
    if [ -f /userdata/system/custom.sh ]; then
        # Written back in place, not with sed -i: custom.sh may be a link to custom_service
        sed "\|^${STARTUP}\$|d" /userdata/system/custom.sh > /userdata/system/custom.sh.tmp && cat /userdata/system/custom.sh.tmp > /userdata/system/custom.sh; rm -f /userdata/system/custom.sh.tmp
    fi

    rm -f "${PORT_SCRIPT}" "${PORT_SCRIPT}.keys" "${PORTS_DIR}/images/greenlight.png"
    if [ -f "${GAMELIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./Greenlight.sh']" "${GAMELIST}" > "${GAMELIST}.tmp" \
            && mv "${GAMELIST}.tmp" "${GAMELIST}"
    fi
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "Greenlight uninstalled."
}

main "$@"
