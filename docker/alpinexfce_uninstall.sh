#!/bin/bash
# Uninstaller for Alpine XFCE (Webtop), installed by alpinexfce.sh.
# Removes the alpine-xfce container and its image. Docker stays installed.
# The desktop's folder (its settings and home folder, with any files you
# saved in it) is kept unless you say Yes when asked; with --ignore-warning
# it is deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/alpine xfce"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Alpine XFCE..."

    bua_remove_container alpine-xfce lscr.io/linuxserver/webtop:latest || exit 1

    if [ -d "${APP_DIR}" ] && bua_ask "Alpine XFCE" \
        "Also delete the desktop's settings and home folder, with any files you saved in it?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi

    echo "Alpine XFCE uninstalled."
    bua_kept "Alpine XFCE files" "${APP_DIR}"
}

main "$@"
