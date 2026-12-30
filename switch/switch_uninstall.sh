#!/bin/bash
# Uninstaller for the Switch emulators, installed by switch.sh. Also removes
# the previous Switch pack, which earlier versions of the add-on installed, if
# any of it is still there (extra/remove-old-pack.sh).
#
# Removes the emulators and their launchers (configgen generators on Batocera
# 43, batocera-launch emulators on 44), the Switch system and its settings
# from EmulationStation, the F1 > Applications entries and their restore at
# boot, and the Switch settings the installer added to batocera.conf.
# Settings chosen in ES get back the emulator's own values first.
#
# Kept unless you say Yes when asked (--ignore-warning answers Yes): your keys,
# firmware, saves and the emulators' settings. Your games, updates and DLC in
# /userdata/roms are never deleted. BUA's Python hook is shared with other
# add-ons, so it stays.

APP_NAME="Switch"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

INSTALL_DIR="/userdata/system/add-ons/switch"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
ROMS="/userdata/roms/switch"
BATOCERA_CONF="/userdata/system/batocera.conf"
EMULATORS=(eden eden-nightly citron suyu ryujinx ryujinx-canary kenjinx)

main() {
    local id
    bua_uninstall_args "$@"
    # Team Pixel Nostalgia's RGS build: its own Switch is not this add-on's to
    # remove
    if [ -f /userdata/system/rgs.version ] && [ ! -d "${INSTALL_DIR}" ]; then
        echo "Team Pixn comes with Switch: there is no BUA Switch add-on to uninstall."
        exit 0
    fi
    echo "Uninstalling ${APP_NAME}..."

    bua_stop "${INSTALL_DIR}/"

    # Each emulator's own values for the settings chosen in ES
    [ -f "${INSTALL_DIR}/switch_config.py" ] && python3 "${INSTALL_DIR}/switch_config.py" --restore >/dev/null 2>&1

    # F1 > Applications entries and their restore at boot
    for id in "${EMULATORS[@]}"; do
        bua_remove_desktop_entry "switch-${id}.desktop"
    done
    bua_remove_boot_line "${INSTALL_DIR}/restore-desktop.sh"

    # Batocera 44: the batocera-launch emulators, under any Python version's folder
    rm -rf /userdata/system/.local/lib/python3*/site-packages/batocera_launch_switch \
           /userdata/system/.local/lib/python3*/site-packages/batocera_launch_switch-*.dist-info
    rm -rf "${INSTALL_DIR:?}"
    rm -f "${ES_CONFIG_DIR}/es_systems_switch.cfg" "${ES_CONFIG_DIR}/es_features_switch.cfg" \
        /userdata/system/configs/evmapy/switch.keys
    rm -f "${ROMS}/_info.txt"

    # The previous pack, if any of it is left
    local old
    if old="$(curl -fsSL "${BUA_RAW}/switch/extra/remove-old-pack.sh")"; then
        eval "${old}"
        remove_old_switch_pack
    fi

    # The installer's settings: a game's own emulator choice stays
    [ -f "${BATOCERA_CONF}" ] && sed -i -E \
        -e '/^switch\.(emulator|core)=(eden|eden-nightly|citron|suyu|ryujinx|ryujinx-canary|kenjinx)-emu$/d' \
        -e '/^switch\.bezel=none$/d' \
        "${BATOCERA_CONF}"

    # Your data: keys, firmware, saves and the emulators' settings
    local data=() dir
    for dir in /userdata/bios/switch /userdata/saves/switch \
        /userdata/system/configs/{eden,eden-nightly,citron,suyu,yuzu,Ryujinx,Ryujinx-canary,Kenji-NX}; do
        [ -e "${dir}" ] && data+=("${dir}")
    done
    if [ "${#data[@]}" -gt 0 ] && bua_ask "Switch" \
        "Also delete your Switch keys, saves, installed firmware and emulator settings?\n\n$(printf '%s\n' "${data[@]}")\n\nYour games are kept either way."; then
        rm -rf "${data[@]}"
        data=()
    fi
    bua_remove_empty_dirs "${ROMS}/images" "${ROMS}" /userdata/roms/switch_update

    bua_reload_games
    echo "${APP_NAME} uninstalled. Restart EmulationStation to remove the Switch system from it."
    bua_kept "Switch keys, firmware, saves and settings" "${data[@]}"
}

main "$@"
