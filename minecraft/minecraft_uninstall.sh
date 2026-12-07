#!/bin/bash
# Uninstaller for Minecraft, installed by minecraft.sh. Removes whichever of
# its editions are installed:
#   - Java Edition (Lunar Client): add-ons/minecraft/minecraftjava
#   - Official Java Edition: add-ons/minecraft (Minecraft and lib/)
#   - Bedrock Edition: add-ons/minecraft/minecraftbedrock
#   - Eaglercraft: only a Ports launcher (Google Chrome, which it runs in, is
#     its own add-on and is kept)
# Removes the launchers and AppImages, the Ports launchers, logos, gamelist
# entries and logs.
# Keeps your worlds, accounts and settings (the hidden folders such as
# .minecraft in those add-on folders), so a reinstall picks them up again.

INSTALL_DIR="/userdata/system/add-ons/minecraft"
PORTS_DIR="/userdata/roms/ports"
GAMELIST="${PORTS_DIR}/gamelist.xml"

# Ports launcher | logo, for each edition
PORT_ENTRIES=(
    "MinecraftJava.sh|Minecraft Java Edition-logo.png"
    "Minecraft.sh|Minecraft-logo.png"
    "MinecraftBedrock.sh|Minecraft Bedrock Edition-logo.png"
    "Eaglercraft.sh|eaglercraft-logo.jpg"
)

main() {
    echo "Uninstalling Minecraft..."

    pkill -f "${INSTALL_DIR}/" 2>/dev/null

    local entry script logo
    for entry in "${PORT_ENTRIES[@]}"; do
        script="${entry%%|*}"
        logo="${entry#*|}"
        # ES keeps a played game's stats in memory and writes them back to
        # gamelist.xml on the next reload, which brings back the entry
        # removed below. Removing the game through ES first drops it.
        curl -s -X POST "http://127.0.0.1:1234/removegames/ports" \
            -d "<gameList><game><path>${PORTS_DIR}/${script}</path></game></gameList>" >/dev/null 2>&1
        rm -f "${PORTS_DIR}/${script}" "${PORTS_DIR}/${script}.keys" "${PORTS_DIR}/images/${logo}"
        if [ -f "${GAMELIST}" ]; then
            xmlstarlet ed -d "/gameList/game[path='./${script}']" "${GAMELIST}" > "${GAMELIST}.tmp" \
                && mv "${GAMELIST}.tmp" "${GAMELIST}"
        fi
    done

    # Program files only; the data folders are kept.
    rm -f "${INSTALL_DIR}/minecraftjava/Minecraft_Launcher.AppImage"
    rm -f "${INSTALL_DIR}/minecraftbedrock/Minecraft_Launcher.AppImage"
    rm -f "${INSTALL_DIR}/Minecraft"
    rm -rf "${INSTALL_DIR:?}/lib"
    local dir
    for dir in "${INSTALL_DIR}/minecraftjava" "${INSTALL_DIR}/minecraftbedrock" "${INSTALL_DIR}"; do
        rmdir "${dir}/minecraft-config" 2>/dev/null
        rmdir "${dir}" 2>/dev/null
    done

    rm -f /userdata/system/logs/minecraft-java.log /userdata/system/logs/minecraft-custom.log \
        /userdata/system/logs/minecraft-bedrock.log
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

    echo "Minecraft uninstalled."
    if [ -d "${INSTALL_DIR}" ]; then
        echo "Your Minecraft worlds, accounts and settings were kept in:"
        echo "  ${INSTALL_DIR}"
        echo "Delete that folder to free the space, or reinstall to use it again."
    fi
}

main "$@"
