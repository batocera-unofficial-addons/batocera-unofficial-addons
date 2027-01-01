#!/bin/bash
# Uninstaller for Xenia Manager, installed by xeniamanager.sh.
# Removes Xenia Manager's program files, its service, its Ports entry, its
# F1 entries and every link it made, and Xenia Netplay if Xenia Manager
# installed it (Xbox 360 games set to use Netplay go back to the default).
# Kept: your games, saves, Xenia itself, save backups
# (/userdata/saves/xenia-manager) and the drop folder
# (/userdata/updates_dlc/xbox360-content, never emptied). Profiles and settings
# (/userdata/system/configs/xenia-manager) are deleted only if you say Yes.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/xenia-manager"
DATA_DIR="/userdata/system/configs/xenia-manager"
APPS_DIR="/userdata/system/.local/share/applications"
ES_DIR="/userdata/system/configs/emulationstation"
INBOX_DIR="/userdata/updates_dlc/xbox360-content"
XM="${APP_DIR}/bin/xenia-manager"

# remove a link only if it points into Xenia Manager's program folder
remove_link() {
    local f
    for f in "$@"; do
        if [ -L "${f}" ]; then
            case "$(readlink "${f}")" in "${APP_DIR}"/*) rm -f "${f}" ;; esac
        fi
    done
    return 0
}

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Xenia Manager..."

    # Xenia Netplay in EmulationStation's emulator menu (written while Netplay
    # is installed): only read at start, so EmulationStation restarts at the end
    es_changed=false
    for f in "${ES_DIR}/es_systems_xenia-manager.cfg" "${ES_DIR}/es_features_xenia-manager.cfg"; do
        [ -f "${f}" ] && es_changed=true
    done

    if [ -x "${XM}" ]; then
        # Xenia settings a game left changed (if it didn't close normally) go back
        "${XM}" recover >/dev/null 2>&1
        # Xenia Netplay, if Xenia Manager installed it: its program files, its
        # EmulationStation entry, and games set to use it go back to the default.
        # Its saves are shared with the other Xenia builds and are kept.
        echo "Removing Xenia Netplay (if installed)..."
        "${XM}" netplay remove >/dev/null 2>&1
    fi

    bua_stop "${APP_DIR}/" "xenia_manager watch"
    bua_remove_service xenia_manager
    bua_remove_game "${BUA_PORTS_DIR}/Xenia Manager.sh" "xenia-manager.png"

    # Links the service made on /userdata
    remove_link "/userdata/system/scripts/xenia-manager.sh" \
        "${APPS_DIR}/xenia-manager.desktop" "${APPS_DIR}/xenia-manager-uninstall.desktop" \
        "${APPS_DIR}/xenia-netplay.desktop" \
        /userdata/system/.local/lib/python3*/site-packages/xenia_manager_netplay*

    rm -f "${ES_DIR}/es_systems_xenia-manager.cfg" "${ES_DIR}/es_features_xenia-manager.cfg"

    # Program files only; the user's data is asked about below
    rm -rf "${APP_DIR:?}" "${APP_DIR}.old"
    rm -f "${DATA_DIR}/installed-by" "${DATA_DIR}/installed-by-bua"
    rm -f /userdata/system/logs/xenia-manager*.log /userdata/system/logs/xenia-manager*.log.[0-9]
    # the drop folder's own README and empty folders; your files there are kept
    bua_remove_empty_dirs "${INBOX_DIR}/updates" "${INBOX_DIR}/dlc"
    [ "$(ls -A "${INBOX_DIR}" 2>/dev/null)" = "README.txt" ] && rm -f "${INBOX_DIR}/README.txt"
    bua_remove_empty_dirs "${INBOX_DIR}" "$(dirname "${INBOX_DIR}")" "${DATA_DIR}"
    # the Python user folder the Netplay link needed, if nothing else uses it
    for d in /userdata/system/.local/lib/python3*/site-packages; do
        [ -d "${d}" ] && bua_remove_empty_dirs "${d}" "${d%/site-packages}"
    done
    bua_remove_empty_dirs /userdata/system/.local/lib

    if [ -d "${DATA_DIR}" ] && bua_ask "Xenia Manager" \
        "Also delete your Xenia Manager profiles and settings?\n\n${DATA_DIR}\n\nGames, saves and save backups are kept either way."; then
        rm -rf "${DATA_DIR:?}"
    fi

    echo "Xenia Manager uninstalled."
    bua_kept "Xenia Manager profiles and settings" "${DATA_DIR}"
    bua_kept "Xenia Manager save backups" /userdata/saves/xenia-manager
    bua_kept "Title updates and DLC in the drop folder" "${INBOX_DIR}"

    if [ "${es_changed}" = true ]; then
        killall -9 emulationstation
    else
        bua_reload_games
    fi
}

main "$@"
