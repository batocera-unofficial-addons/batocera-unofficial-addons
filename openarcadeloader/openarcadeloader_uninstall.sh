#!/bin/bash
# Uninstaller for Open Arcade Loader, installed by openarcadeloader.sh.
# Removes the loader, its Wine runner, its EmulationStation systems and
# options, and its F1 entry. Never touches games. It asks before deleting the
# control settings and the saves that games keep in the Wine prefixes (No
# keeps them, and a reinstall picks them up again). What games write in their
# own folder is in /userdata/saves/<system> and is always kept.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/openarcadeloader"
CONFIG_DIR="/userdata/system/configs/openarcadeloader"
ES_DIR="/userdata/system/configs/emulationstation"
CONF="/userdata/system/batocera.conf"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Open Arcade Loader..."

    # The loader ends its game and Wine on SIGTERM; then anything left
    pkill -TERM -x arcade-loader 2>/dev/null && sleep 3
    bua_stop "${APP_DIR}/"

    if [ -f "${APP_DIR}/extra/es_systems.py" ]; then
        python3 "${APP_DIR}/extra/es_systems.py" remove "${APP_DIR}/es_systems.state"
    fi
    rm -f "${ES_DIR}/es_systems_openarcadeloader.cfg" "${ES_DIR}/es_features_openarcadeloader.cfg"

    # Games set to it go back to their system's default emulator. Written back
    # in place, so the file keeps its owner and links.
    if grep -qE '\.(emulator|core)=openarcadeloader$' "${CONF}" 2>/dev/null; then
        sed -E '/\.(emulator|core)=openarcadeloader$/d' "${CONF}" > "${CONF}.oal" \
            && cat "${CONF}.oal" > "${CONF}"
        rm -f "${CONF}.oal"
    fi

    # batocera-launch emulator, under any Python version's folder
    rm -rf /userdata/system/.local/lib/python3*/site-packages/batocera_launch_openarcadeloader \
           /userdata/system/.local/lib/python3*/site-packages/batocera_launch_openarcadeloader-*.dist-info

    # Program files only; settings and saves are asked about below
    local f
    for f in arcade-loader payloads systemprofiles linuxloader linuxloader-run squashfs-mount VERSION wine-runners \
             generator extra cache gui.sh es_systems.state .wine-installed .install; do
        rm -rf "${APP_DIR:?}/${f:?}"
    done
    if cmp -s "${APP_DIR}/launcher.yaml" "${APP_DIR}/.launcher.yaml.installed"; then
        rm -f "${APP_DIR}/launcher.yaml"
    fi
    rm -f "${APP_DIR}/.launcher.yaml.installed"
    # The ready-made prefixes that the ones in use were copied from
    rm -rf "${APP_DIR:?}"/wine-prefix/*.base "${APP_DIR:?}"/wine-prefix/*.version
    rm -f /userdata/system/logs/openarcadeloader-install.log /userdata/system/logs/openarcadeloader-gui.log \
          "${CONFIG_DIR}/es-options.yaml"
    rm -rf /userdata/system/logs/openarcadeloader

    bua_remove_desktop_entry openarcadeloader.desktop \
        "${CONFIG_DIR}/openarcadeloader.desktop" "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_empty_dirs "${CONFIG_DIR}" "${APP_DIR}/wine-prefix" "${APP_DIR}/userprofiles" "${APP_DIR}"

    if [ -d "${APP_DIR}" ] && bua_ask "Open Arcade Loader" \
        "Also delete your control settings, and the saves games keep in Wine?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi

    echo "Open Arcade Loader uninstalled."
    bua_kept "Control settings and saves" "${APP_DIR}"

    # EmulationStation reads its systems and options only at start
    killall -9 emulationstation 2>/dev/null
    exit 0
}

main "$@"
