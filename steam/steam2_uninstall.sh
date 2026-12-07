#!/bin/bash
# Uninstaller for Steam, installed by steam2.sh.
# Removes the Steam AppImage and BUA's launcher scripts, the steam system
# settings BUA put in EmulationStation and batocera.conf, the Big Picture and
# game launchers BUA made in /userdata/roms/steam (with their images and
# gamelist entries), the desktop entry and its boot-time restore, and the
# custom.sh lines.
# Keeps your Steam login, installed games and saves (everything else in
# /userdata/system/add-ons/steam), so a reinstall picks them up again.
# Batocera's own Steam games (.steam files) in /userdata/roms/steam are left
# alone.

INSTALL_DIR="/userdata/system/add-ons/steam"
CONFIG_DIR="/userdata/system/configs/steam"
RESTORE_SCRIPT="${CONFIG_DIR}/restore_desktop_entry.sh"
ENSURE_SCRIPT="${INSTALL_DIR}/extra/ensure_steam_batocera_conf.sh"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
BATOCERA_CONF="/userdata/system/batocera.conf"
ROMS_DIR="/userdata/roms/steam"
GAMELIST="${ROMS_DIR}/gamelist.xml"

main() {
    echo "Uninstalling Steam..."

    pkill -f "${INSTALL_DIR}/" 2>/dev/null

    # Launchers BUA made: Big Picture and one per game. They all run
    # something in INSTALL_DIR; Batocera's own .steam files don't.
    local launcher name removed=""
    for launcher in "${ROMS_DIR}"/*.sh; do
        [ -f "${launcher}" ] || continue
        grep -qE "${INSTALL_DIR}([/\"' ]|$)" "${launcher}" || continue
        name="$(basename "${launcher}" .sh)"
        removed="${removed}<game><path>${launcher}</path></game>"
        rm -f "${launcher}" "${launcher}.keys" "${ROMS_DIR}/images/${name}.jpg"
        if [ -f "${GAMELIST}" ]; then
            xmlstarlet ed -d "/gameList/game[path='./${name}.sh']" "${GAMELIST}" > "${GAMELIST}.tmp" \
                && mv "${GAMELIST}.tmp" "${GAMELIST}"
        fi
    done
    rm -f "${ROMS_DIR}/images/steamlogo.jpg"
    # ES keeps a played game's stats in memory and writes them back to
    # gamelist.xml, which would bring the entries back.
    if [ -n "${removed}" ]; then
        curl -s -X POST "http://127.0.0.1:1234/removegames/steam" \
            -d "<gameList>${removed}</gameList>" >/dev/null 2>&1
    fi
    rmdir "${ROMS_DIR}/images" "${ROMS_DIR}" 2>/dev/null

    # Program files only; Steam's own data is kept.
    rm -f "${INSTALL_DIR}/steam" "${INSTALL_DIR}/Launcher" \
        "${INSTALL_DIR}/create-steam-launchers.sh" "${INSTALL_DIR}/lbfix.sh"
    rm -rf "${INSTALL_DIR:?}/extra"
    rmdir "${INSTALL_DIR}" 2>/dev/null

    rm -f "${ES_CONFIG_DIR}/es_systems_steam.cfg" "${ES_CONFIG_DIR}/es_features_steam.cfg"
    # The settings the installer added; Batocera's own steam system needs
    # its own emulator again
    sed -i '/^steam\.emulator=sh$/d; /^steam\.core=sh$/d; /^steam\.bezel=none$/d' "${BATOCERA_CONF}" 2>/dev/null

    rm -f /usr/share/applications/Steam.desktop
    rm -f "${CONFIG_DIR}/Steam.desktop" "${RESTORE_SCRIPT}"
    rmdir "${CONFIG_DIR}" 2>/dev/null
    if [ -f /userdata/system/custom.sh ]; then
        # Written back in place, not with sed -i: custom.sh may be a link to custom_service
        sed "\|${RESTORE_SCRIPT}|d; \|${ENSURE_SCRIPT}|d" /userdata/system/custom.sh > /userdata/system/custom.sh.tmp && cat /userdata/system/custom.sh.tmp > /userdata/system/custom.sh; rm -f /userdata/system/custom.sh.tmp
    fi

    echo "Steam uninstalled."
    if [ -d "${INSTALL_DIR}" ]; then
        echo "Your Steam login, installed games and saves were kept in:"
        echo "  ${INSTALL_DIR}"
        echo "Delete that folder to free the space, or reinstall to use it again."
    fi

    # The steam system BUA added is gone; EmulationStation must restart to
    # drop it
    killall -9 emulationstation
}

main "$@"
