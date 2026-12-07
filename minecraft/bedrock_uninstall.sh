#!/bin/bash
# Uninstaller for Minecraft Bedrock Edition, installed by bedrock.sh (the
# arm64 app list's Minecraft Bedrock; on x86 the Minecraft add-on installs it
# and minecraft_uninstall.sh removes it).
# Removes the launcher AppImage, the Ports launcher, logo and gamelist entry,
# and the log. Leaves the other Minecraft editions alone.
# Keeps your worlds and settings (the hidden folders in
# /userdata/system/add-ons/minecraft/minecraftbedrock), so a reinstall picks
# them up again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/minecraft/minecraftbedrock"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Minecraft Bedrock Edition..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/MinecraftBedrock.sh" "Minecraft Bedrock Edition-logo.png"
    rm -f "${APP_DIR}/Minecraft_Launcher.AppImage" /userdata/system/logs/minecraft-bedrock.log
    bua_remove_empty_dirs "${APP_DIR}/minecraft-config" "${APP_DIR}" /userdata/system/add-ons/minecraft
    bua_reload_games

    echo "Minecraft Bedrock Edition uninstalled."
    bua_kept "Minecraft Bedrock worlds and settings" "${APP_DIR}"
}

main "$@"
