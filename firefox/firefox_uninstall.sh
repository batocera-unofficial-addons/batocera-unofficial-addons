#!/bin/bash
# Firefox uninstaller for Batocera. Removes Firefox, the Ports
# launcher and its gamelist entry, the desktop entry and the custom.sh line that restores it.
#   curl -L https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/firefox/firefox_uninstall.sh | bash
# Asks before deleting your profile (bookmarks, logins, settings): No keeps them,
# and a reinstall picks them up again. With --ignore-warning they are
# deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

# Same names and values as firefox.sh
APPNAME="Firefox"
DESKTOP_FILE="/usr/share/applications/${APPNAME}.desktop"
PERSISTENT_DESKTOP="/userdata/system/configs/${APPNAME,,}/${APPNAME}.desktop"
RESTORE_SCRIPT="/userdata/system/configs/${APPNAME,,}/restore_desktop_entry.sh"
CUSTOM_STARTUP="/userdata/system/custom.sh"

main() {
    bua_uninstall_args "$@"
    echo "========================================="
    echo "Uninstalling: ${APPNAME}"
    echo "========================================="
    echo ""

    echo "Stopping ${APPNAME}..."
    # The launcher starts it as ./Firefox.AppImage; the browser itself runs from the AppImage mount
    pkill -f "${APPNAME}\.AppImage" 2>/dev/null
    pkill -f "/tmp/\.mount_Firefo" 2>/dev/null

    # Remove the startup line before the script it points at
    if [ -f "${CUSTOM_STARTUP}" ]; then
        echo "Removing ${APPNAME} entry from custom.sh"
        # Written back in place, not with sed -i: custom.sh may be a link to custom_service
        sed "\|${RESTORE_SCRIPT}|d" "${CUSTOM_STARTUP}" > "${CUSTOM_STARTUP}.tmp" && cat "${CUSTOM_STARTUP}.tmp" > "${CUSTOM_STARTUP}"; rm -f "${CUSTOM_STARTUP}.tmp"
    fi

    echo "Removing desktop entry"
    rm -f "${DESKTOP_FILE}" "${PERSISTENT_DESKTOP}" "${RESTORE_SCRIPT}"
    rm -rf "/userdata/system/configs/${APPNAME,,}"

    # The launcher sets HOME to this directory, so the Firefox profile is in it
    # too: asked about below
    echo "Removing the program files in /userdata/system/add-ons/${APPNAME,,}"
    bua_remove_program_files "/userdata/system/add-ons/${APPNAME,,}"

    echo "Removing Ports launcher and logo"
    rm -f /userdata/roms/ports/Firefox.sh /userdata/roms/ports/images/firefox-logo.png
    rm -f /userdata/system/logs/firefox.log

    if [ -f /userdata/roms/ports/gamelist.xml ]; then
        echo "Removing ${APPNAME} entry from gamelist.xml"
        xmlstarlet ed -d "/gameList/game[path='./Firefox.sh']" /userdata/roms/ports/gamelist.xml > /userdata/roms/ports/gamelist.xml.tmp && mv /userdata/roms/ports/gamelist.xml.tmp /userdata/roms/ports/gamelist.xml
        rm -f /userdata/roms/ports/gamelist.xml.tmp
    fi

    bua_ask_data "${APPNAME}" "${APPNAME} profile (bookmarks, logins, settings)" "/userdata/system/add-ons/${APPNAME,,}"
    echo "Refreshing Ports menu..."
    curl -s http://127.0.0.1:1234/reloadgames

    echo ""
    echo "========================================="
    echo "Uninstallation complete: ${APPNAME}"
    echo "========================================="
}

main "$@"
