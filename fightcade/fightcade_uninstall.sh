#!/bin/bash
# Uninstaller for Fightcade, installed by fightcade.sh.
# Removes the Ports launcher, its key mapping, logo and gamelist entry, the
# /usr/bin/wine link Fightcade makes while it runs, and the log.
# Fightcade's folder (/userdata/system/add-ons/fightcade) holds the program
# and also your login, the ROMs it downloaded and your replays, so it asks
# before deleting it (No keeps it; a reinstall starts it afresh, so copy out
# what you want first). With --ignore-warning it is deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/fightcade"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Fightcade..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/Fightcade.sh" "fightcade-logo.png"

    # Only Fightcade's own link; never a wine that something else put there
    case "$(readlink /usr/bin/wine 2>/dev/null)" in
        "${APP_DIR}"/*) rm -f /usr/bin/wine ;;
    esac
    rm -f /userdata/system/logs/fightcade.log

    if [ -d "${APP_DIR}" ] && bua_ask "Fightcade" \
        "Also delete Fightcade's folder, with your login, the ROMs it downloaded and your replays?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi
    bua_reload_games

    echo "Fightcade uninstalled."
    bua_kept "Fightcade login, ROMs and replays" "${APP_DIR}"
}

main "$@"
