#!/bin/bash
# Uninstaller for RecompLauncher, installed by recomplauncher.sh.
# Removes the app, the Recomp system, every launcher it added to a console,
# and the changes that let those consoles list them. The recomps installed in
# RecompLauncher, with its library and saves, are deleted only if you say Yes.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"
bua_uninstall_args "$@"

APP_NAME="RecompLauncher"
APP_DIR="/userdata/system/add-ons/recomplauncher"
CONF_DIR="/userdata/system/configs/recomplauncher"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
ROMS_DIR="/userdata/roms/recomp"
BATOCERA_CONF="/userdata/system/batocera.conf"
DATA_DIR="/userdata/system/.local/share/com.recomplauncher.app"

echo "Uninstalling ${APP_NAME}..."
bua_stop "${APP_DIR}/" "/tmp/.mount_recomp"

# Where the recomps are, read before anything is removed
library="$(jq -r '.settings.library_dir // empty' "${DATA_DIR}/library.json" 2>/dev/null)"

# Every launcher in Recomp and in the consoles, with its images, gamelist
# entry and settings, and the es_systems files
if [ -f "${APP_DIR}/recomp_sync.py" ] && ! python3 "${APP_DIR}/recomp_sync.py" --remove; then
    echo "Could not take the recomps out of EmulationStation's lists; nothing else was removed."
    exit 1
fi

# The Recomp folder, unless another Batocera using the same ROMs folder
# (a network share) still has recomps in it
if ! grep -qs '^# recomp-box: *[0-9a-f]' "${ROMS_DIR}"/*.sh; then
    rm -rf "${ROMS_DIR:?}"
fi
rm -f "${ES_CONFIG_DIR}/es_systems_recomp.cfg" "${ES_CONFIG_DIR}/es_features_recomp.cfg"
rm -f "${ES_CONFIG_DIR}"/es_systems_zz_recomp_*.cfg
sed -i '/^recomp\./d; /^recomp\[/d' "${BATOCERA_CONF}" 2>/dev/null

bua_remove_desktop_entry RecompLauncher.desktop
bua_remove_desktop_entry RecompSettings.desktop
bua_remove_boot_line "${CONF_DIR}/restore.sh"
rm -rf "${CONF_DIR}" "${APP_DIR}"
rm -f /userdata/system/logs/recomplauncher.log

if [ -d "${DATA_DIR}" ] || [ -d "${library:-/nonexistent}" ]; then
    size="$(du -shc "${DATA_DIR}" ${library:+"${library}"} 2>/dev/null | tail -1 | cut -f1)"
    if bua_ask "${APP_NAME}" "Also delete the recomps installed in ${APP_NAME}, with their saves and settings (${size})?\n\n${library}\n${DATA_DIR}"; then
        rm -rf "${DATA_DIR:?}"
        # Only the folder RecompLauncher makes itself: a player can point its
        # library at a folder that holds other things
        case "${library}" in
            /userdata/system/Games/"Recomp Library") rm -rf "${library}"; bua_remove_empty_dirs /userdata/system/Games ;;
            ?*) echo "Your recomps are in a folder you chose, so it was left: ${library}" ;;
        esac
    else
        bua_kept "recomps, saves and settings" "${library:-/nonexistent}" "${DATA_DIR}"
    fi
fi

echo "${APP_NAME} uninstalled."
# The Recomp system is gone; EmulationStation must restart to drop it
killall -9 emulationstation
