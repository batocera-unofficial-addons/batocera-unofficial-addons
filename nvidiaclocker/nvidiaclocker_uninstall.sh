#!/bin/bash
# Uninstaller for NVIDIA Clocker, installed by nicolai-6/batocera-nvidia-clocker's
# install.sh. That repo has no uninstaller, so BUA keeps this one.
# Removes the Ports runner, its logo and gamelist entry, and the tool's folder
# (/userdata/roms/ports/.data/nvidia_clocker: the scripts, nvidia-smi and the
# clock settings in config.sh, which an install replaces anyway).
# Clocks it set last only until the next reboot.

PORTS_DIR="/userdata/roms/ports"
GAMELIST="${PORTS_DIR}/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/nvidia_clocker_runner.sh"
DATA_DIR="${PORTS_DIR}/.data/nvidia_clocker"

main() {
    echo "Uninstalling NVIDIA Clocker..."

    # ES keeps a played game's stats in memory and writes them back to
    # gamelist.xml on the next reload, which brings back the entry removed
    # below. Removing the game through ES first drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>${PORT_SCRIPT}</path></game></gameList>" >/dev/null 2>&1

    rm -rf "${DATA_DIR:?}"
    rmdir "${PORTS_DIR}/.data" 2>/dev/null
    rm -f "${PORT_SCRIPT}" "${PORT_SCRIPT}.keys" "${PORTS_DIR}/images/nvidia_clocker.png"

    if [ -f "${GAMELIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./nvidia_clocker_runner.sh']" "${GAMELIST}" > "${GAMELIST}.tmp" \
            && mv "${GAMELIST}.tmp" "${GAMELIST}"
    fi
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "NVIDIA Clocker uninstalled. Clocks it set stay until the next reboot."
}

main "$@"
