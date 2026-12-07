#!/bin/bash
# Uninstaller for Jellyfin, installed by jellyfin.sh.
# Removes the jellyfin container and its image. Docker stays installed.
# Jellyfin's settings and library database (config) are kept unless you say
# Yes when asked; with --ignore-warning they are deleted without asking.
# Your movies and TV shows (data/movies, data/tvshows) are never deleted.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/jellyfin"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Jellyfin..."

    bua_remove_container jellyfin lscr.io/linuxserver/jellyfin || exit 1

    if [ -d "${APP_DIR}/config" ] && bua_ask "Jellyfin" \
        "Also delete Jellyfin's settings and library database?\n\n${APP_DIR}/config\n\nYour movies and TV shows are kept either way."; then
        rm -rf "${APP_DIR:?}/config"
    fi
    bua_remove_empty_dirs "${APP_DIR}/data/movies" "${APP_DIR}/data/tvshows" "${APP_DIR}/data" "${APP_DIR}"

    echo "Jellyfin uninstalled."
    bua_kept "Jellyfin settings and media" "${APP_DIR}/config" "${APP_DIR}/data/movies" "${APP_DIR}/data/tvshows"
}

main "$@"
