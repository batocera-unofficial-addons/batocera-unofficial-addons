#!/bin/bash
# Uninstaller for Stremio on Batocera arm64, installed by stremio-arm64.sh.
# Removes the Stremio Flatpak, the Ports launcher, image and key mapping,
# and its hidden entry in the Applications (flatpak) system. Stremio's own
# settings (/userdata/system/.var/app/com.stremio.Stremio) are kept.
# The Flatpak add-on and shared runtimes are left installed.

APP_ID="com.stremio.Stremio"
FLATPAK="/userdata/system/add-ons/flatpak/bin/flatpak"
FLATPAK_UPDATE="/userdata/system/add-ons/flatpak/bin/batocera-flatpak-update"
PORTS_DIR="/userdata/roms/ports"
PORTS_GAMELIST="${PORTS_DIR}/gamelist.xml"
FLATPAK_GAMELIST="/userdata/roms/flatpak/gamelist.xml"
FLATPAK_ENTRY="Stremio.flatpak"

remove_file() {
    if [ -f "$1" ]; then
        echo "Removing: $1"
        rm -f "$1"
    fi
}

echo "========================================="
echo "Uninstalling: Stremio (arm64)"
echo "========================================="
echo ""

pkill -f "$APP_ID" >/dev/null 2>&1

if [ -x "$FLATPAK" ] && "$FLATPAK" info --system "$APP_ID" >/dev/null 2>&1; then
    echo "Uninstalling Flatpak: $APP_ID"
    "$FLATPAK" uninstall --system -y --noninteractive "$APP_ID" || echo "Warning: could not uninstall $APP_ID"
fi

remove_file "${PORTS_DIR}/stremio.sh"
remove_file "${PORTS_DIR}/stremio.sh.keys"
remove_file "${PORTS_DIR}/images/stremio.png"
remove_file "/userdata/roms/flatpak/${FLATPAK_ENTRY}"
remove_file "/userdata/roms/flatpak/images/Stremio.png"

if command -v xmlstarlet >/dev/null 2>&1; then
    for entry in "${PORTS_GAMELIST}|./stremio.sh" "${FLATPAK_GAMELIST}|./${FLATPAK_ENTRY}"; do
        list="${entry%%|*}"
        path="${entry#*|}"
        [ -f "$list" ] || continue
        xmlstarlet ed -d "/gameList/game[path='${path}']" "$list" > "${list}.tmp" && mv "${list}.tmp" "$list"
        rm -f "${list}.tmp"
    done
fi

[ -x "$FLATPAK_UPDATE" ] && "$FLATPAK_UPDATE" >/dev/null 2>&1
curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

echo ""
echo "Stremio settings were kept in /userdata/system/.var/app/${APP_ID} (if any)."
echo "========================================="
echo "Uninstallation complete: Stremio"
echo "========================================="
