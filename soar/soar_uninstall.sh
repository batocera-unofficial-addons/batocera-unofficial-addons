#!/bin/bash
# Uninstaller for Soar, installed by soar.sh.
# Removes the soar program and the config BUA put in ~/.config/soar.
# Soar keeps the apps you install with it in its own folder
# (/userdata/system/add-ons/soar), so it asks before deleting them (No keeps
# them). With --ignore-warning they are deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/soar"
CONFIG_DIR="/userdata/system/.config/soar"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Soar..."

    bua_stop "${APP_DIR}/bin/soar"
    rm -f "${APP_DIR}/bin/soar" "${CONFIG_DIR}/config.toml"
    bua_remove_empty_dirs "${CONFIG_DIR}" "${APP_DIR}/bin" "${APP_DIR}"

    if [ -d "${APP_DIR}" ] && bua_ask "Soar" \
        "Also delete the apps you installed with Soar?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi

    echo "Soar uninstalled."
    bua_kept "Soar apps" "${APP_DIR}"
}

main "$@"
