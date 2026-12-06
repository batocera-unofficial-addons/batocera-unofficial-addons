#!/bin/bash
# Uninstaller for Chiaki, installed by chiaki.sh.
# Removes the AppImage, the Ports launcher, logo and gamelist entry, the
# desktop entry and its boot-time restore (script and custom.sh line), and the
# log the launcher creates. The launcher sets HOME to the add-on folder, so
# chiaki-ng's settings and cache are removed with it.

INSTALL_DIR="/userdata/system/add-ons/chiaki"
DESKTOP_FILE="/usr/share/applications/chiaki.desktop"
custom_startup="/userdata/system/custom.sh"

main() {
    echo "Removing Chiaki..."

    # ES keeps a played game's stats (playcount, lastplayed) in memory and
    # writes them back to gamelist.xml on the next reload, which brings back
    # the entry removed below. Removing the game through ES first, while its
    # launcher still exists, drops it from memory.
    curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
        -d "<gameList><game><path>/userdata/roms/ports/Chiaki.sh</path></game></gameList>" >/dev/null 2>&1

    rm -rf "${INSTALL_DIR:?}"
    rm -rf /userdata/system/configs/chiaki
    rm -f "${DESKTOP_FILE}"
    rm -f /userdata/roms/ports/Chiaki.sh /userdata/roms/ports/images/chiakilogo.png
    rm -f /userdata/system/logs/chiaki.log

    # Launchers from before the HOME change kept settings in / (RAM, gone at
    # the next reboot anyway)
    rm -rf /.config/Chiaki /.cache/Chiaki

    if [ -f "${custom_startup}" ]; then
        sed -i '\#/userdata/system/configs/chiaki/restore_desktop_entry.sh#d' "${custom_startup}"
    fi

    # removegames does nothing on Batocera 43 (an ES bug fixed after 43.1), so
    # ES can still hold the stats. Reload once without the launcher: ES saves
    # what it holds, then drops the game. Wait for that before the delete, so
    # nothing writes the entry back.
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1
    for _ in $(seq 1 20); do
        curl -s http://127.0.0.1:1234/systems/ports/games 2>/dev/null | grep -q '/userdata/roms/ports/Chiaki.sh' || break
        sleep 0.5
    done

    if [ -f /userdata/roms/ports/gamelist.xml ]; then
        xmlstarlet ed -d "/gameList/game[path='./Chiaki.sh']" /userdata/roms/ports/gamelist.xml > /userdata/roms/ports/gamelist.xml.tmp \
            && mv /userdata/roms/ports/gamelist.xml.tmp /userdata/roms/ports/gamelist.xml
    fi
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "Chiaki has been removed."
}

main "$@"
