#!/bin/bash
# Uninstaller for Sunshine, installed by sunshine.sh (x86_64) or
# sunshine-arm64.sh (ARM64).
# Stops and removes the sunshine service, the AppImage, the libraries the
# installer added and the logs.
# Sunshine's settings, with your login and paired devices, are kept unless
# you say Yes when asked; with --ignore-warning they are deleted without
# asking. They are in the add-on folder on x86_64 (the service sets HOME
# there) and in /userdata/system/.config/sunshine on ARM64.
# The nvidia folder NVIDIA Patcher keeps in Sunshine's folder is left for
# NVIDIA Patcher's own uninstaller.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/sunshine"
CONFIGS=("${APP_DIR}/.config/sunshine" "/userdata/system/.config/sunshine")

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Sunshine..."

    bua_remove_service sunshine
    # The AppImage runs as ./sunshine.AppImage and mounts in /tmp/.mount_sunshi*
    bua_stop "sunshine.AppImage" "/.mount_sunshi"
    rm -f "${APP_DIR}/sunshine.AppImage" "${APP_DIR}/sunshine.AppImage.new"
    # lib, and what programs leave in a home folder (the service sets HOME
    # to APP_DIR on x86_64)
    rm -rf "${APP_DIR:?}/lib" "${APP_DIR:?}/.cache" "${APP_DIR:?}/.dbus" "${APP_DIR:?}/.gvfs"
    rm -f /userdata/system/logs/sunshine.log*

    local config found=""
    for config in "${CONFIGS[@]}"; do
        [ -d "${config}" ] && found="${found}\n${config}"
    done
    if [ -n "${found}" ] && bua_ask "Sunshine" \
        "Also delete Sunshine's settings, with your login and paired devices?\n${found}"; then
        rm -rf "${CONFIGS[@]}"
    fi
    bua_remove_empty_dirs "${APP_DIR}/.config" "${APP_DIR}"

    echo "Sunshine uninstalled."
    bua_kept "Sunshine settings, login and paired devices" "${CONFIGS[@]}"
}

main "$@"
