#!/bin/bash
# Uninstaller for Quiver Launcher, installed by quiverlauncher.sh.
# Removes the AppImage, the quiver EmulationStation system with its launchers, and the log.
# Asks before deleting your Quiver library: No keeps them,
# and a reinstall picks them up again. With --ignore-warning they are
# deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_NAME="QuiverLauncher"

ADDONS_DIR="/userdata/system/add-ons"
LOGS_DIR="/userdata/system/logs"
ROMS_DIR="/userdata/roms/quiver"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
BATOCERA_CONF="/userdata/system/batocera.conf"

main() {
    bua_uninstall_args "$@"
    echo "Removing ${APP_NAME}..."

    # Quiver 4 keeps its library in data/, 3.x beside the AppImage
    bua_remove_program_files "${ADDONS_DIR}/${APP_NAME,,}" data Apps Backups apps.json settings.json
    bua_ask_data "Quiver Launcher" "Quiver library (settings and the apps and games it installed, with their saves)" \
        "${ADDONS_DIR}/${APP_NAME,,}"
    rm -rf "${ROMS_DIR:?}"
    rm -f "${ES_CONFIG_DIR}/es_systems_quiver.cfg" "${ES_CONFIG_DIR}/es_features_quiver.cfg"
    rm -f "${LOGS_DIR}/${APP_NAME,,}.log"
    # System settings (quiver.x) and per-game ones Batocera adds (quiver["Game.sh"].x)
    sed -i '/^quiver\./d; /^quiver\[/d' "${BATOCERA_CONF}" 2>/dev/null || true

    # Desktop entry (F1 > Applications) and its boot-time restore
    local conf_dir="/userdata/system/configs/${APP_NAME,,}"
    rm -f /usr/share/applications/QuiverLauncher.desktop "${conf_dir}/QuiverLauncher.desktop"
    if [ -f "${conf_dir}/restore_desktop_entry.sh" ]; then
        # Written back in place, not with sed -i: custom.sh may be a link to custom_service
        [ -f /userdata/system/custom.sh ] && { sed "\|${conf_dir}/restore_desktop_entry.sh|d" /userdata/system/custom.sh > /userdata/system/custom.sh.tmp && cat /userdata/system/custom.sh.tmp > /userdata/system/custom.sh; rm -f /userdata/system/custom.sh.tmp; }
        rm -f "${conf_dir}/restore_desktop_entry.sh"
    fi
    rmdir "${conf_dir}" 2>/dev/null

    echo "${APP_NAME} has been removed."

    # The quiver system is gone; EmulationStation must restart to drop it
    killall -9 emulationstation
}

main "$@"
