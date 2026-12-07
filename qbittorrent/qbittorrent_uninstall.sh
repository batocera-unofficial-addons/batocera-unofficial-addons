#!/bin/bash
# Uninstaller for qBittorrent, installed by qbittorrent.sh.
# Removes /userdata/system/add-ons/qbittorrent (the program, its
# desktop entry and the script that restores it at boot), the F1 Applications
# entry and its custom.sh line.
# Keeps your qBittorrent settings and torrent list (/userdata/system/.config/qBittorrent, /userdata/system/.local/share/qBittorrent),
# so a reinstall picks them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/qbittorrent"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling qBittorrent..."

    bua_stop "${APP_DIR}/"
    bua_remove_desktop_entry "qbittorrent.desktop"
    bua_remove_boot_line "/userdata/system/add-ons/qbittorrent/extra/startup.sh"
    rm -rf "${APP_DIR:?}"

    echo "qBittorrent uninstalled."
    bua_kept "qBittorrent settings and torrent list" "/userdata/system/.config/qBittorrent" "/userdata/system/.local/share/qBittorrent"
}

main "$@"
