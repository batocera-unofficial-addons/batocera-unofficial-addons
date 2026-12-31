#!/bin/bash
# Uninstaller for the Switch 2 emulators (Eglantine, Lichii),
# installed by eglantine.sh.
# Removes the emulators, their launchers (configgen generators, or
# batocera-launch emulators on Batocera 44+), the Switch 2 system and its
# settings in EmulationStation, the F1 > Applications entries and the
# installer's batocera.conf settings. Each emulator's settings first get back
# its own values for the options chosen in ES.
# Asks before deleting your data: keys and firmware (/userdata/bios/switch2),
# saves and each emulator's data (/userdata/saves/switch2) and settings
# (/userdata/system/configs/<emulator>). Games in /userdata/roms/switch2 are
# always kept.
# BUA's Python hook is shared with other add-ons, so it stays.

APP_NAME="Switch 2"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

INSTALL_DIR="/userdata/system/add-ons/eglantine"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
ROMS="/userdata/roms/switch2"
BATOCERA_CONF="/userdata/system/batocera.conf"
EMULATORS=(eglantine lichii)
# Earlier versions also installed Orchid
OLD_EMULATORS=(orchid)
NAMES=(Eglantine Lichii Orchid)

main() {
    bua_uninstall_args "$@"
    # Team Pixel Nostalgia's RGS build: its own Switch 2 is not this add-on's to
    # remove
    if [ -f /userdata/system/rgs.version ] && [ ! -d "${INSTALL_DIR}" ]; then
        echo "Team Pixn comes with Switch 2: there is no BUA Switch 2 add-on to uninstall."
        exit 0
    fi
    echo "Uninstalling ${APP_NAME}..."

    bua_stop "${INSTALL_DIR}/"

    # Each emulator's own values for the settings chosen in ES
    [ -f "${INSTALL_DIR}/eglantine_config.py" ] && python3 "${INSTALL_DIR}/eglantine_config.py" --restore >/dev/null 2>&1

    # F1 > Applications entries and their restore at boot
    local id name
    for id in "${EMULATORS[@]}" "${OLD_EMULATORS[@]}"; do
        bua_remove_desktop_entry "switch2-${id}.desktop"
    done
    bua_remove_boot_line "${INSTALL_DIR}/restore-desktop.sh"

    # Earlier versions: "(emulator)" entries in the Switch 2 list, F1 entries
    # kept in configs/eglantine and their restore at boot
    for name in "${NAMES[@]}"; do
        [ -f "${ROMS}/${name}.sw2" ] && bua_remove_game "${ROMS}/${name}.sw2" "${name,,}.png"
        bua_remove_desktop_entry "${name}.desktop" "/userdata/system/configs/eglantine/${name}.desktop"
    done
    bua_remove_boot_line /userdata/system/configs/eglantine/restore_desktop_entry.sh
    rm -f /userdata/system/configs/eglantine/restore_desktop_entry.sh

    # Batocera 44: the batocera-launch emulators, under any Python version's folder
    rm -rf /userdata/system/.local/lib/python3*/site-packages/batocera_launch_eglantine \
           /userdata/system/.local/lib/python3*/site-packages/batocera_launch_eglantine-*.dist-info
    rm -rf "${INSTALL_DIR:?}"
    rm -f "${ES_CONFIG_DIR}/es_systems_switch2.cfg" "${ES_CONFIG_DIR}/es_features_switch2.cfg" \
        /userdata/system/logs/eglantine.log "${ROMS}/_info.txt" \
        "${ROMS}/theme.xml" "${ROMS}/images/switch2-logo.svg"

    # The installer's settings: a game's own emulator choice stays
    [ -f "${BATOCERA_CONF}" ] && sed -i -E \
        -e '/^switch2\.(emulator|core)=(eglantine|lichii|orchid)$/d' \
        -e '/^switch2\.bezel=none$/d' \
        "${BATOCERA_CONF}"

    # Your data: keys, firmware, saves, the emulators' data and settings
    local data=() dir
    for dir in /userdata/bios/switch2 /userdata/saves/switch2 \
        /userdata/system/configs/{eglantine,lichii,orchid}; do
        [ -e "${dir}" ] && data+=("${dir}")
    done
    if [ "${#data[@]}" -gt 0 ] && bua_ask "Switch 2" \
        "Also delete your Switch 2 keys, saves, installed firmware, updates, DLC and emulator settings?\n\n$(printf '%s\n' "${data[@]}")\n\nYour games are kept either way."; then
        rm -rf "${data[@]}"
        data=()
    fi
    bua_remove_empty_dirs "${ROMS}/images" "${ROMS}"

    echo "${APP_NAME} uninstalled."
    bua_kept "Switch 2 keys, firmware, saves and settings" "${data[@]}"

    # EmulationStation reads its systems only at start
    killall -9 emulationstation 2>/dev/null
    return 0
}

main "$@"
