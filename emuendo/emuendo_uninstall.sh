#!/bin/bash
# Uninstaller for Emuendo, installed by emuendo.sh.
# Removes the Emuendo emulator (from the Switch emulators and its launcher), its Ryujinx build, the
# setup in Ports and its boot line, sets the games that started with Emuendo back to the Switch
# default and takes the games' BCAT data it put in the saves out again. Asks before deleting the
# invite and Emuendo's own Ryujinx settings. The Switch add-on, its Ryujinx and the saves, keys,
# firmware, updates and DLC are left alone.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/emuendo"
CONFIG_DIR="/userdata/system/configs/emuendo"
BATOCERA_CONF="/userdata/system/batocera.conf"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Emuendo..."

    bua_stop "${APP_DIR}/"
    # A game that was running: its server line in /etc/hosts and the helper's firewall rules
    if [ -f /etc/hosts ] && grep -q "# emuendo" /etc/hosts; then
        grep -v "# emuendo" /etc/hosts > /tmp/emuendo-hosts && cat /tmp/emuendo-hosts > /etc/hosts
        rm -f /tmp/emuendo-hosts
    fi
    if command -v iptables >/dev/null 2>&1; then
        while iptables -w -t nat -D OUTPUT -j EMUENDO 2>/dev/null; do :; done
        iptables -w -t nat -F EMUENDO 2>/dev/null
        iptables -w -t nat -X EMUENDO 2>/dev/null
    fi

    # Emuendo out of the Switch emulators
    removed=""
    if [ -f "${APP_DIR}/emuendo_launch.py" ]; then
        removed=$(python3 "${APP_DIR}/emuendo_launch.py" --remove-emulator)
    fi
    # The games' BCAT data Emuendo put in the shared saves (what it wrote, if still unchanged)
    if [ -f "${APP_DIR}/emuendo_launch.py" ]; then
        python3 "${APP_DIR}/emuendo_launch.py" --forget-bcat
    fi
    # Games and the system set to Emuendo go back to the Switch default
    if [ -f "${BATOCERA_CONF}" ]; then
        sed -i -E '/^switch(\["[^"]*"\])?\.(emulator=Emuendo|core=NetPlay)$/d' "${BATOCERA_CONF}"
    fi

    # Its launcher: the batocera-launch emulator (44 and later) or the configgen generator (43 and earlier)
    user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())' 2>/dev/null)
    if [ -n "${user_site}" ]; then
        rm -rf "${user_site}/batocera_launch_emuendo" "${user_site}/batocera_launch_emuendo-1.0.dist-info"
    fi

    bua_remove_game "${BUA_PORTS_DIR}/Emuendo.sh" "emuendo-logo.png"
    bua_remove_boot_line "add-ons/emuendo/emuendo_launch.py"

    # Everything but the invite: the Ryujinx build, the setup, the generator, the setup's browser profile
    if [ -d "${APP_DIR}" ]; then
        find "${APP_DIR}" -mindepth 1 -maxdepth 1 ! -name invite.json -exec rm -rf {} +
    fi
    rm -f /userdata/system/logs/emuendo.log /userdata/system/logs/emuendo-helper.log
    rm -f /userdata/system/configs/evmapy/Emuendo.keys

    if [ -e "${APP_DIR}/invite.json" ] && bua_ask "Emuendo" \
        "Also delete your Emuendo invite (server address and invite code)?\n\n${APP_DIR}/invite.json"; then
        rm -f "${APP_DIR}/invite.json"
    fi
    if [ -d "${CONFIG_DIR}" ] && bua_ask "Emuendo" \
        "Also delete Emuendo's Ryujinx settings (its graphics and online settings)?\nYour saves are not in it.\n\n${CONFIG_DIR}"; then
        # Its bis folder is a link to the shared saves: only the link is removed
        rm -rf "${CONFIG_DIR:?}"
    fi
    bua_remove_empty_dirs "${APP_DIR}"

    echo "Emuendo uninstalled."
    bua_kept "Emuendo invite details" "${APP_DIR}"
    bua_kept "Emuendo settings" "${CONFIG_DIR}"
    if [ -n "${removed}" ]; then
        # EmulationStation reads the Switch emulators only when it starts; BUA restarts it when it closes
        killall -9 emulationstation
    else
        bua_reload_games
    fi
}

main "$@"
