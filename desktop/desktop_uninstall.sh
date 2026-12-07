#!/bin/bash
# Uninstaller for Desktop (Webtop), installed by desktop.sh.
# Removes the desktop container and its Webtop image, the Desktop AppImage
# (/userdata/system/add-ons/desktop), and the Ports launcher, key mapping,
# logos and gamelist entry.
# Keeps Docker and Portainer, which the Docker add-on owns (uninstall Docker
# to remove them), and BUA's own symlink_manager service. Files you saved in
# the desktop were saved in /userdata, which the container used as its home,
# so they stay too.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/desktop"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Desktop..."

    bua_stop "${APP_DIR}/"
    if command -v docker >/dev/null 2>&1; then
        docker rm -f desktop >/dev/null 2>&1
        local images
        images="$(docker images --filter=reference='lscr.io/linuxserver/webtop:*' -q 2>/dev/null)"
        # shellcheck disable=SC2086  # one image ID per word
        [ -n "${images}" ] && docker rmi ${images} >/dev/null 2>&1
    fi

    bua_remove_game "${BUA_PORTS_DIR}/BatoDesktop.sh" "desktop-logo.png" "desktop-marquee.png"
    rm -rf "${APP_DIR:?}"
    bua_reload_games

    echo "Desktop uninstalled. Docker and Portainer were kept."
}

main "$@"
