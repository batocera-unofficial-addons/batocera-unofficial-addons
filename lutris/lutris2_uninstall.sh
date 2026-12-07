#!/bin/bash
# Uninstaller for LUTRIS (v2 — RunImage build)

echo "========================================="
echo "Uninstalling: LUTRIS"
echo "========================================="
echo ""

# Remove desktop files
rm -f "/userdata/system/configs/lutris/Lutris.desktop"
rm -f "/usr/share/applications/Lutris.desktop"

# Remove Lutris's boot line from custom.sh (only its own: other add-ons have
# restore_desktop_entry.sh lines too). Written back in place, not with
# sed -i, so a custom.sh that links to custom_service stays a link.
CUSTOM_SH="/userdata/system/custom.sh"
if [ -f "${CUSTOM_SH}" ]; then
    grep -vF "/userdata/system/configs/lutris/restore_desktop_entry.sh" "${CUSTOM_SH}" > "${CUSTOM_SH}.tmp"
    cat "${CUSTOM_SH}.tmp" > "${CUSTOM_SH}"
    rm -f "${CUSTOM_SH}.tmp"
fi

# Remove batocera.conf emulator entries
sed -i '/^lutris\.emulator=/d; /^lutris\.core=/d' /userdata/system/batocera.conf 2>/dev/null || true

# Remove EmulationStation config
rm -f "/userdata/system/configs/emulationstation/es_systems_lutris.cfg"
rm -f "/userdata/system/configs/emulationstation/es_features_lutris.cfg"

# Remove Lutris system roms (launchers + generated game entries)
rm -rf "/userdata/roms/lutris"

# Remove install directory and configs
rm -rf "/userdata/system/add-ons/lutris"
rm -rf "/userdata/system/configs/lutris"

echo ""
echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

echo ""
echo "========================================="
echo "Uninstallation complete: LUTRIS"
echo "========================================="
