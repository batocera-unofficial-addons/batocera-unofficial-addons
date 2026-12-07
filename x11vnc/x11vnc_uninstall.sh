#!/bin/bash
# Uninstaller for X11VNC, installed by x11vnc.sh.
# Stops and removes the x11vnc service, the x11vnc program and its log.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/x11vnc"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling X11VNC..."

    bua_remove_service x11vnc
    bua_stop "${APP_DIR}/"
    rm -rf "${APP_DIR:?}"
    rm -f /userdata/system/logs/x11vnc.log

    echo "X11VNC uninstalled."
}

main "$@"
