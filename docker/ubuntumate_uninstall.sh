#!/bin/bash
# Uninstaller for Ubuntu MATE (Webtop), installed by ubuntumate.sh.
# Removes the ubuntu-mate container and its image. Docker stays installed.
# The desktop's folder (its settings and home folder, with any files you
# saved in it) is kept unless you say Yes when asked; with --ignore-warning
# it is deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/ubuntu mate"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Ubuntu MATE..."

    bua_remove_container ubuntu-mate lscr.io/linuxserver/webtop:ubuntu-mate || exit 1

    if [ -d "${APP_DIR}" ] && bua_ask "Ubuntu MATE" \
        "Also delete the desktop's settings and home folder, with any files you saved in it?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi

    echo "Ubuntu MATE uninstalled."
    bua_kept "Ubuntu MATE files" "${APP_DIR}"
}

main "$@"
