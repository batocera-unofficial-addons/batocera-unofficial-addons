#!/bin/bash
# Uninstaller for Lutris, installed by lutris2.sh.
# Removes the Lutris AppImage and BUA's launcher scripts, the lutris system
# settings BUA put in EmulationStation and batocera.conf, LutrisView and the
# game launchers BUA made in /userdata/roms/lutris (with their images and
# gamelist entries), and the desktop entry with its boot-time restore and
# custom.sh line. Also removes the old build (lutris.sh) and its Ports entry.
# The launcher sets HOME to /userdata/system/add-ons/lutris, so Lutris keeps
# its library, logins, settings, runners and the games in ~/Games there. It
# asks before deleting them (No keeps them, and a reinstall picks them up
# again). With --ignore-warning they are deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/lutris"
CONFIG_DIR="/userdata/system/configs/lutris"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
BATOCERA_CONF="/userdata/system/batocera.conf"
ROMS_DIR="/userdata/roms/lutris"
GAMELIST="${ROMS_DIR}/gamelist.xml"

# LutrisView and one launcher per game. They all run something in APP_DIR;
# anything else in the folder is left alone. Not bua_remove_game: it can
# reload the game lists once per game, and EmulationStation restarts below.
remove_launchers() {
    local launcher name
    for launcher in "${ROMS_DIR}"/*.sh; do
        [ -f "${launcher}" ] || continue
        grep -qF "${APP_DIR}/" "${launcher}" || continue
        name="$(basename "${launcher}" .sh)"
        rm -f "${launcher}" "${launcher}.keys" "${ROMS_DIR}/images/${name}.jpg"
        if [ -f "${GAMELIST}" ]; then
            xmlstarlet ed -d "/gameList/game[path='./${name}.sh']" "${GAMELIST}" > "${GAMELIST}.tmp" \
                && mv "${GAMELIST}.tmp" "${GAMELIST}"
            rm -f "${GAMELIST}.tmp"
        fi
    done
    rm -f "${ROMS_DIR}/images/lutrislogo.jpg"
    if [ -f "${GAMELIST}" ] && ! grep -q "<game[ >]" "${GAMELIST}"; then
        rm -f "${GAMELIST}"
    fi
    bua_remove_empty_dirs "${ROMS_DIR}/images" "${ROMS_DIR}"
}

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Lutris..."

    bua_stop "${APP_DIR}/"
    remove_launchers
    # The old build (lutris.sh) had a Ports entry instead
    if [ -f "${BUA_PORTS_DIR}/Lutris.sh" ]; then
        bua_remove_game "${BUA_PORTS_DIR}/Lutris.sh" "lutrislogo.jpg"
    fi

    # Program files only; the user's data is asked about below. lutris_part_*
    # and lutris.tar.xz are leftovers of the old build (lutris.sh).
    rm -f "${APP_DIR}/lutris" "${APP_DIR}/lutris.new" "${APP_DIR}/Launcher" \
        "${APP_DIR}/create-lutris-launchers.sh" \
        "${APP_DIR}"/lutris_part_* "${APP_DIR}/lutris.tar.xz"
    rm -rf "${APP_DIR:?}/extra"

    rm -f "${ES_CONFIG_DIR}/es_systems_lutris.cfg" "${ES_CONFIG_DIR}/es_features_lutris.cfg"
    # The settings the installer added
    sed -i '/^lutris\.emulator=sh$/d; /^lutris\.core=sh$/d; /^lutris\.bezel=none$/d' "${BATOCERA_CONF}" 2>/dev/null

    bua_remove_desktop_entry Lutris.desktop \
        "${CONFIG_DIR}/Lutris.desktop" "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_empty_dirs "${CONFIG_DIR}" "${APP_DIR}"

    if [ -d "${APP_DIR}" ] && bua_ask "Lutris" \
        "Also delete your Lutris games, logins and settings?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi

    echo "Lutris uninstalled."
    bua_kept "Lutris games, logins and settings" "${APP_DIR}"

    # The lutris system is gone; EmulationStation must restart to drop it
    killall -9 emulationstation 2>/dev/null
    return 0
}

main "$@"
