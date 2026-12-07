#!/bin/bash
# Uninstaller for Plex, installed by plex.sh.
# Removes the Plex HTPC Flatpak and its hidden entry in Batocera's flatpak
# system, and the Ports launcher, key mapping, logo and gamelist entry.
# Asks before deleting your Plex login and settings
# (/userdata/saves/flatpak/data/.var/app/tv.plex.PlexHTPC); No keeps them. With
# --ignore-warning they are deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_ID="tv.plex.PlexHTPC"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Plex..."

    bua_stop "${APP_ID}"
    bua_remove_game "${BUA_PORTS_DIR}/plex.sh" "plex.png"
    bua_remove_flatpak "${APP_ID}" "your Plex login and settings" "Plex.flatpak"
    bua_reload_games

    echo "Plex uninstalled."
    bua_kept "Plex login and settings" "${BUA_FLATPAK_DATA}/${APP_ID}"
}

main "$@"
