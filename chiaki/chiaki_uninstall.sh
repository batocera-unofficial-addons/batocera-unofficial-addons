#!/bin/bash
# Uninstaller for Chiaki, installed by chiaki.sh.
# Removes the AppImage and its icon, the Ports launcher, logo and gamelist
# entry, the desktop entry and its boot-time restore (script and custom.sh
# line), and the log.
# The launcher sets HOME to Chiaki's folder, so chiaki-ng keeps its settings
# there, including the consoles you registered. It asks before deleting them
# (No keeps them, and a reinstall picks them up again). With --ignore-warning
# they are deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/chiaki"
CONFIG_DIR="/userdata/system/configs/chiaki"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Chiaki..."

    # The launcher runs ./Chiaki.AppImage from APP_DIR, which mounts itself
    # in /tmp/.mount_Chiaki*
    bua_stop "${BUA_PORTS_DIR}/Chiaki.sh" "Chiaki.AppImage" "/.mount_Chiaki"
    bua_remove_game "${BUA_PORTS_DIR}/Chiaki.sh" "chiakilogo.png"

    # Program files and cache only; the settings are asked about below
    rm -f "${APP_DIR}/Chiaki.AppImage"
    rm -rf "${APP_DIR:?}/extra" "${APP_DIR:?}/.cache"
    rm -f /userdata/system/logs/chiaki.log
    # Launchers from before the HOME change kept settings in / (RAM, gone at
    # the next reboot anyway)
    rm -rf /.config/Chiaki /.cache/Chiaki

    bua_remove_desktop_entry chiaki.desktop \
        "${CONFIG_DIR}/chiaki.desktop" "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_empty_dirs "${CONFIG_DIR}" "${APP_DIR}"

    if [ -d "${APP_DIR}" ] && bua_ask "Chiaki" \
        "Also delete your Chiaki settings, with the consoles you registered?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi
    bua_reload_games

    echo "Chiaki uninstalled."
    bua_kept "Chiaki settings and registered consoles" "${APP_DIR}"
}

main "$@"
