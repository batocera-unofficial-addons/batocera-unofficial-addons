#!/bin/bash
# Uninstaller for Armagetron Advanced, installed by armagetron.sh.
# Removes the AppImage, the Ports launcher, keys, logo and
# gamelist entry, and the log and config link the launcher creates.
# Asks before deleting your settings and saves: No keeps them,
# and a reinstall picks them up again. With --ignore-warning they are
# deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

app_dir="/userdata/system/add-ons/armagetron"
config_dir="${app_dir}/armagetron-config"
log_file="/userdata/system/logs/armagetron.log"
PORTS_DIR="/userdata/roms/ports"
GAME_LIST="${PORTS_DIR}/gamelist.xml"

main() {
    bua_uninstall_args "$@"
    echo "Removing Armagetron Advanced..."
    bua_remove_program_files "${app_dir}" armagetron-config
    rm -f "${PORTS_DIR}/Armagetron.sh" "${PORTS_DIR}/Armagetron.sh.keys" "${PORTS_DIR}/images/armagetron-logo.png"
    rm -f "${log_file}"

    # The launcher links ${HOME}/.config/armagetron to the config dir
    local config_symlink
    for config_symlink in "/.config/armagetron" "/userdata/system/.config/armagetron"; do
        if [ "$(readlink "${config_symlink}")" = "${config_dir}" ]; then
            rm -f "${config_symlink}"
        fi
    done

    if [ -f "${GAME_LIST}" ]; then
        xmlstarlet ed -d "/gameList/game[path='./Armagetron.sh']" "${GAME_LIST}" > "${GAME_LIST}.tmp" \
            && mv "${GAME_LIST}.tmp" "${GAME_LIST}"
    fi
    bua_ask_data "Armagetron Advanced" "Armagetron settings" "${config_dir}" "/userdata/system/.armagetronad"
    bua_remove_empty_dirs "${app_dir}"
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "Armagetron Advanced has been removed."
}

main "$@"
