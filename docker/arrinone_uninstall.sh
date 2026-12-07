#!/bin/bash
# Uninstaller for Arr-In-One, installed by arrinone.sh.
# Removes the arr-in-one container and its image. Docker stays installed.
# The apps' settings (config) are kept unless you say Yes when asked; with
# --ignore-warning they are deleted without asking. They are always kept
# while Arr-In-One Downloaders is installed, whose containers use the same
# folder.
# Your TV shows, movies, music and downloads are never deleted.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/arrinone"
# Arr-In-One Downloaders' containers (arrdownloaders.sh)
DOWNLOADERS="qbittorrent deluge transmission aria2 flood hadouken nzbget sabnzbd rdtclient flaresolverr rtorrent"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Arr-In-One..."

    bua_remove_container arr-in-one ghcr.io/thespad/arr-in-one || exit 1

    local name downloaders=""
    for name in ${DOWNLOADERS}; do
        docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qxF -- "${name}" && downloaders="${downloaders} ${name}"
    done
    if [ -n "${downloaders}" ]; then
        echo "Kept the settings folder: Arr-In-One Downloaders (${downloaders# }) still uses it."
    elif [ -d "${APP_DIR}/config" ] && bua_ask "Arr-In-One" \
        "Also delete the settings of Sonarr, Radarr and the other Arr-In-One apps?\n\n${APP_DIR}/config\n\nYour TV shows, movies, music and downloads are kept either way."; then
        rm -rf "${APP_DIR:?}/config"
    fi
    bua_remove_empty_dirs "${APP_DIR}/tv" "${APP_DIR}/movies" "${APP_DIR}/music" "${APP_DIR}/downloads" "${APP_DIR}"

    echo "Arr-In-One uninstalled."
    bua_kept "Arr-In-One settings and media" "${APP_DIR}/config" "${APP_DIR}/tv" \
        "${APP_DIR}/movies" "${APP_DIR}/music" "${APP_DIR}/downloads"
}

main "$@"
