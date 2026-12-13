#!/bin/bash
# Uninstaller for Windows Game Tools, installed by windowsgametools.sh.
# Removes the app, its Ports launcher, images and gamelist entry, and its log.
# Keeps what it made for your games: launchers (autorun.cmd), compressed or
# extracted games, runtimes waiting in /userdata/system/wine/exe, and the
# Wine bottles. Bottle backups in /userdata/saves/windows-game-tools are
# removed after a question (LB+RB in the BUA app: removed without asking).

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"
bua_uninstall_args "$@"

APPNAME="Windows Game Tools"
INSTALL_DIR="/userdata/system/add-ons/windowsgametools"
BACKUPS="/userdata/saves/windows-game-tools"

echo "Uninstalling ${APPNAME}..."
bua_stop "${INSTALL_DIR}/"
bua_remove_game "${BUA_PORTS_DIR}/WindowsGameTools.sh" windowsgametools-logo.png windowsgametools-marquee.png

# The folder holds only the app (backups live in /userdata/saves)
rm -rf "${INSTALL_DIR}"
rm -f /userdata/system/logs/windows-game-tools.log /userdata/system/logs/windows-game-tools.out

bua_reload_games

if [ -d "${BACKUPS}" ]; then
    size="$(du -sh "${BACKUPS}" 2>/dev/null | cut -f1)"
    if bua_ask "${APPNAME}" "Delete the Wine bottle backups (${size}) in ${BACKUPS}?"; then
        rm -rf "${BACKUPS}"
    else
        bua_kept "Wine bottle backups" "${BACKUPS}"
    fi
fi

echo "${APPNAME} uninstalled. Your games, their launchers and their Wine bottles were kept."
