#!/bin/bash
# Uninstaller for PortMaster, installed by portmaster.sh.
# Removes PortMaster itself (/userdata/system/.local/share/PortMaster, with its
# runtimes), the downloaded installer, the Ports launcher, logo and gamelist
# entry, and the install log.
# Keeps the ports you installed with PortMaster (their folders and launchers
# in /userdata/roms/ports). They need PortMaster to run, so reinstall it to
# play them again.

INSTALL_DIR="/userdata/system/add-ons/portmaster"
PORTMASTER_DIR="/userdata/system/.local/share/PortMaster"
PORTS_DIR="/userdata/roms/ports"
GAMELIST="${PORTS_DIR}/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/PortMaster.sh"

main() {
    echo "Uninstalling PortMaster..."

    pkill -f "${PORTMASTER_DIR}/" 2>/dev/null

    # ES keeps a played game's stats in memory and writes them back to
    # gamelist.xml on the next reload, which brings back the entry removed
    # below. Removing the game through ES first drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>${PORT_SCRIPT}</path></game></gameList>" >/dev/null 2>&1

    rm -rf "${PORTMASTER_DIR:?}" "${INSTALL_DIR:?}"
    rm -f "${PORT_SCRIPT}" "${PORT_SCRIPT}.keys" "${PORTS_DIR}/images/portmasterlogo.png"
    rm -f /userdata/system/portmaster.log

    if [ -f "${GAMELIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./PortMaster.sh']" "${GAMELIST}" > "${GAMELIST}.tmp" \
            && mv "${GAMELIST}.tmp" "${GAMELIST}"
    fi
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "PortMaster uninstalled."
    echo "The ports you installed with it were kept in ${PORTS_DIR}."
    echo "They need PortMaster to run: reinstall it to play them again."
}

main "$@"
