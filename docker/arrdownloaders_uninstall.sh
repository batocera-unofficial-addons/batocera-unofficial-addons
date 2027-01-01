#!/bin/bash
# Uninstaller for Arr-In-One Downloaders, installed by arrdownloaders.sh.
# Removes every downloader container it can install and their images.
# Docker stays installed.
# The downloaders share Arr-In-One's folder (/userdata/system/add-ons/
# arrinone), so nothing there is deleted: Arr-In-One's settings and your TV
# shows, movies, music and downloads stay. The downloaders' own settings
# folders in downloads are kept unless you say Yes when asked; with
# --ignore-warning they are deleted without asking. The usenet-blackhole
# folder is removed when it is empty.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

DOWNLOADS_DIR="/userdata/system/add-ons/arrinone/downloads"

# container:image, as arrdownloaders.sh runs them
DOWNLOADERS=(
    qbittorrent:lscr.io/linuxserver/qbittorrent
    deluge:lscr.io/linuxserver/deluge
    transmission:lscr.io/linuxserver/transmission
    aria2:p3terx/aria2-pro
    flood:jesec/flood
    hadouken:hadouken/hadouken
    nzbget:lscr.io/linuxserver/nzbget
    sabnzbd:lscr.io/linuxserver/sabnzbd
    rdtclient:ghcr.io/rogerfar/rdtclient
    flaresolverr:ghcr.io/flaresolverr/flaresolverr
    rtorrent:crazymax/rtorrent-rutorrent
)

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Arr-In-One Downloaders..."

    local entry
    for entry in "${DOWNLOADERS[@]}"; do
        bua_remove_container "${entry%%:*}" "${entry#*:}" || exit 1
    done

    local own=() dir
    for dir in "${DOWNLOADS_DIR}/flood-config" "${DOWNLOADS_DIR}/rtorrent" "${DOWNLOADS_DIR}/rdtclient-db" \
        "${DOWNLOADS_DIR}"/{qbittorrent,deluge,transmission,aria2,nzbget,sabnzbd}-config; do
        [ -d "${dir}" ] && own+=("${dir}")
    done
    if [ "${#own[@]}" -gt 0 ] && bua_ask "Arr-In-One Downloaders" \
        "Also delete the downloaders' settings folders, and anything rTorrent downloaded there?\n\n$(printf '%s\n' "${own[@]}")"; then
        rm -rf "${own[@]}"
    fi
    bua_remove_empty_dirs "${DOWNLOADS_DIR}/usenet-blackhole"

    echo "Arr-In-One Downloaders uninstalled."
    bua_kept "Downloaders' settings folders" "${own[@]}"
}

main "$@"
