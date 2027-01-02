#!/bin/bash
# Uninstaller for RecompLauncher, installed by recomplauncher.sh.
# Removes the app, the Recomp system, every launcher it added to a console,
# and the changes that let those consoles list them. Asks before deleting your
# recomps (with RecompLauncher's library and saves) and your choices in Recomp
# Settings. Files you put in the Recomp folder yourself are left there.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/recomplauncher"
CONFIG_DIR="/userdata/system/configs/recomplauncher"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
ROMS_DIR="/userdata/roms/recomp"
BATOCERA_CONF="/userdata/system/batocera.conf"
DATA_DIR="/userdata/system/.local/share/com.recomplauncher.app"
SETTINGS="${APP_DIR}/settings.json"
# The folder RecompLauncher makes for its recomps, unless the user picked one
OWN_LIBRARY="/userdata/system/Games/Recomp Library"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling RecompLauncher..."

    bua_stop "${APP_DIR}/" "/tmp/.mount_recomp"
    # Where the recomps are, read before anything is removed
    library="$(jq -r '.settings.library_dir // empty' "${DATA_DIR}/library.json" 2>/dev/null)"

    # Before the recomps: this can make EmulationStation write out its lists,
    # which would bring back the entries of recomps already taken out
    if shared_roms; then
        echo "Another Batocera still has recomps in ${ROMS_DIR}, so RecompLauncher's entry there was left."
    else
        bua_remove_game "${ROMS_DIR}/RecompLauncher.sh" "recomplauncher-logo.png"
        # The system's logo
        rm -f "${ROMS_DIR}/theme.xml" "${ROMS_DIR}/images/recomplauncher-wordmark.png"
    fi

    # Every launcher in Recomp and in the consoles, with its images, gamelist
    # entry and settings, and the es_systems files
    if [ -f "${APP_DIR}/recomp_sync.py" ] && ! python3 "${APP_DIR}/recomp_sync.py" --remove; then
        echo "Could not take the recomps out of EmulationStation's lists. Uninstall again to finish."
        exit 1
    fi
    # The Recomp folder, unless something else is in it
    if ! grep -qs '<game[ >]' "${ROMS_DIR}/gamelist.xml"; then
        rm -f "${ROMS_DIR}/gamelist.xml" "${ROMS_DIR}/gamelist.xml.old"
    fi
    bua_remove_empty_dirs "${ROMS_DIR}/images" "${ROMS_DIR}"
    [ -d "${ROMS_DIR}" ] && echo "Other files are in ${ROMS_DIR}, so it was left."

    rm -f "${ES_CONFIG_DIR}/es_systems_recomp.cfg" "${ES_CONFIG_DIR}/es_features_recomp.cfg"
    rm -f "${ES_CONFIG_DIR}"/es_systems_zz_recomp_*.cfg
    sed -i '/^recomp\./d; /^recomp\[/d' "${BATOCERA_CONF}" 2>/dev/null

    # Everything in the add-on's folder but the choices in Recomp Settings
    [ -d "${APP_DIR}" ] && find "${APP_DIR}" -mindepth 1 ! -path "${SETTINGS}" -delete
    rm -f /userdata/system/logs/recomplauncher.log

    bua_remove_desktop_entry RecompLauncher.desktop "${CONFIG_DIR}/RecompLauncher.desktop"
    bua_remove_desktop_entry RecompSettings.desktop "${CONFIG_DIR}/RecompSettings.desktop" "${CONFIG_DIR}/restore.sh"
    bua_remove_boot_line "${CONFIG_DIR}/restore.sh"
    bua_remove_empty_dirs "${CONFIG_DIR}" "${APP_DIR}"

    remove_user_data

    echo "RecompLauncher uninstalled."
    # The Recomp system is gone; EmulationStation must restart to drop it
    killall -9 emulationstation
}

# True if another Batocera using the same ROMs folder (a network share) has
# recomps in it: each launcher lists the ids of the boxes that want it
shared_roms() {
    grep -hs '^# recomp-box:' "${ROMS_DIR}"/*.sh | tr ' ' '\n' | grep -xE '[0-9a-f]{12}' \
        | grep -qvxF -- "$(cat "${APP_DIR}/box.id" 2>/dev/null)"
}

remove_user_data() {
    local dir size question
    local data=()
    for dir in "${library}" "${DATA_DIR}"; do
        [ -n "${dir}" ] && [ -d "${dir}" ] && data+=("${dir}")
    done
    if [ "${#data[@]}" -gt 0 ]; then
        size="$(du -shc "${data[@]}" 2>/dev/null | tail -1 | cut -f1)"
        question="Also delete the recomps installed in RecompLauncher, with their saves and settings (${size})?\n\n$(printf '%s\\n' "${data[@]}")"
    elif [ -f "${SETTINGS}" ]; then
        question="Also delete your choices in Recomp Settings?"
    else
        return
    fi
    if ! bua_ask "RecompLauncher" "${question}"; then
        bua_kept "recomps, saves and settings" "${data[@]}" "${SETTINGS}"
        return
    fi
    rm -rf "${DATA_DIR:?}"
    rm -f "${SETTINGS}"
    bua_remove_empty_dirs "${APP_DIR}"
    # A folder the user picked can hold other things
    if [ "${library}" = "${OWN_LIBRARY}" ]; then
        rm -rf "${OWN_LIBRARY:?}"
        bua_remove_empty_dirs "${OWN_LIBRARY%/*}"
    elif [ -d "${library:-/nonexistent}" ]; then
        echo "Your recomps are in a folder you chose, so it was left: ${library}"
    fi
}

main "$@"
