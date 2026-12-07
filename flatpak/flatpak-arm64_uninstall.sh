#!/bin/bash
# Uninstaller for Flatpak (Batocera arm64), installed by flatpak-arm64.sh.
# Removes the Flatpak bundle, its /usr/bin links and boot restore script,
# and the EmulationStation "Applications" system.
# Installed apps and runtimes (/userdata/saves/flatpak) and their roms
# (/userdata/roms/flatpak) are removed only if you choose to.

APP_DIR="/userdata/system/add-ons/flatpak"
CONFIG_DIR="/userdata/system/configs/flatpak"
RESTORE_SCRIPT="${CONFIG_DIR}/restore_links.sh"
CUSTOM_SCRIPT="/userdata/system/custom.sh"
ES_SYSTEM_CFG="/userdata/system/configs/emulationstation/es_systems_flatpak.cfg"
FLATPAK_DATA="/userdata/saves/flatpak"
ROMS_DIR="/userdata/roms/flatpak"

echo "========================================="
echo "Uninstalling: Flatpak (arm64)"
echo "========================================="
echo ""

if [ "$(uname -m)" != "aarch64" ]; then
    echo "This uninstaller is for the arm64 Flatpak add-on only. Nothing to do."
    exit 0
fi

REMOVE_APPS=0
if [ -d "${FLATPAK_DATA}/binaries/app" ] || [ -d "${FLATPAK_DATA}/binaries/runtime" ]; then
    if dialog --title "Flatpak" --defaultno --yesno \
        "Also remove all installed Flatpak apps and runtimes?\n\n${FLATPAK_DATA}\n${ROMS_DIR}\n\nChoose No to keep them for a later reinstall." 12 60 2>/dev/null; then
        REMOVE_APPS=1
    fi
fi

pkill -f "${APP_DIR}/sharun" >/dev/null 2>&1

# /usr/bin links, only if they are ours
for tool in flatpak batocera-flatpak-update; do
    if [ "$(readlink "/usr/bin/$tool")" = "${APP_DIR}/bin/$tool" ]; then
        echo "Removing link: /usr/bin/$tool"
        rm -f "/usr/bin/$tool"
    fi
done

if [ -f "$CUSTOM_SCRIPT" ] && grep -qF "$RESTORE_SCRIPT" "$CUSTOM_SCRIPT"; then
    echo "Removing boot restore line from custom.sh"
    # Written back in place, not with sed -i: custom.sh may be a link to custom_service
    sed "\|${RESTORE_SCRIPT}|d" "$CUSTOM_SCRIPT" > "$CUSTOM_SCRIPT.tmp" && cat "$CUSTOM_SCRIPT.tmp" > "$CUSTOM_SCRIPT"; rm -f "$CUSTOM_SCRIPT.tmp"
fi
if [ -f "$RESTORE_SCRIPT" ]; then
    echo "Removing: $RESTORE_SCRIPT"
    rm -f "$RESTORE_SCRIPT"
    rmdir "$CONFIG_DIR" 2>/dev/null
fi

pkill -f "${APP_DIR}/store" >/dev/null 2>&1
for f in /usr/share/applications/flatpak-store.desktop "${CONFIG_DIR}/flatpak-store.desktop"; do
    if [ -f "$f" ]; then
        echo "Removing: $f"
        rm -f "$f"
    fi
done
rmdir "$CONFIG_DIR" 2>/dev/null

if [ -f "$ES_SYSTEM_CFG" ]; then
    echo "Removing: $ES_SYSTEM_CFG"
    rm -f "$ES_SYSTEM_CFG"
fi

if [ -d "$APP_DIR" ]; then
    echo "Removing: $APP_DIR"
    rm -rf "$APP_DIR"
fi

if [ "$REMOVE_APPS" = "1" ]; then
    echo "Removing installed apps and runtimes: $FLATPAK_DATA"
    rm -rf "$FLATPAK_DATA"
    echo "Removing app entries: $ROMS_DIR"
    rm -rf "$ROMS_DIR"
else
    echo "Kept installed apps and runtimes in $FLATPAK_DATA"
fi

echo ""
echo "Flatpak has been uninstalled."

# The Applications system is gone: EmulationStation must restart
killall -9 emulationstation
