#!/bin/bash

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    appimage_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/"
else
    dialog --title "Steam" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

# Step 2: Download Steam
echo "Downloading Steam..."

mkdir -p /userdata/system/add-ons/steam

########################################
# Overlay migration from .steam.config #
########################################
SRC="/userdata/system/add-ons/steam/.steam.config/overlays/upperdir/home/steam"
DEST="/userdata/system/add-ons/steam"
CONFIG_DIR="/userdata/system/add-ons/steam/.steam.config"

# Check if overlay directory exists
if [ -d "$SRC" ]; then
    echo "Steam overlay detected — migrating data from .steam.config..."

    # Copy files into main Steam directory (preserve attributes)
    cp -a "$SRC"/. "$DEST"/

    # If copy is successful, delete .steam.config
    if [ $? -eq 0 ]; then
        echo "Copy complete — removing .steam.config..."
        rm -rf "$CONFIG_DIR"
        echo "Overlay migration cleanup complete."
    else
        echo "Copy failed — .steam.config preserved!"
    fi
else
    echo "No Steam overlay present, skipping migration."
fi
########################################

steam_file="/userdata/system/add-ons/steam/steam"

# Always replaced, once the new version is complete
wget -q --show-progress -O "$steam_file.new" "https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/steam.AppImage" && mv -f "$steam_file.new" "$steam_file"

if [ $? -ne 0 ]; then
    rm -f "$steam_file.new"
    dialog --title "Steam" --msgbox "Failed to download Steam." 8 60
    exit 1
fi

chmod a+x /userdata/system/add-ons/steam/steam
echo "Steam marked as executable."

# Create persistent configuration and log directories
mkdir -p /userdata/system/logs
mkdir -p /userdata/system/configs/steam
mkdir -p /userdata/system/add-ons/steam/extra
DESKTOP_FILE="/usr/share/applications/Steam.desktop"
PERSISTENT_DESKTOP="/userdata/system/configs/steam/Steam.desktop"
ICON_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/steam/extra/icon.png"
INSTALL_DIR="/userdata/system/add-ons/steam"

# fetch <url> <file>: replaces the file only when the download is complete
fetch() {
    if ! wget --show-progress -qO "$2.new" "$1" || [ ! -s "$2.new" ]; then
        rm -f "${2:?}.new"
        dialog --title "Steam" --msgbox "Failed to download ${2##*/}. Check your connection and install Steam again." 8 60
        exit 1
    fi
    mv -f "$2.new" "$2"
}

echo "Downloading Steam helper scripts..."
SCRIPTS_BASE_URL="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/steam/extra"
fetch "${SCRIPTS_BASE_URL}/Launcher2" "/userdata/system/add-ons/steam/Launcher"
fetch "${SCRIPTS_BASE_URL}/create-steam-launchers2.sh" "/userdata/system/add-ons/steam/create-steam-launchers.sh"
fetch "${SCRIPTS_BASE_URL}/lbfix.sh" "/userdata/system/add-ons/steam/lbfix.sh"
fetch "${SCRIPTS_BASE_URL}/ensure_steam_batocera_conf.sh" "/userdata/system/add-ons/steam/extra/ensure_steam_batocera_conf.sh"

chmod +x /userdata/system/add-ons/steam/Launcher
chmod +x /userdata/system/add-ons/steam/create-steam-launchers.sh
chmod +x /userdata/system/add-ons/steam/lbfix.sh
chmod +x /userdata/system/add-ons/steam/extra/ensure_steam_batocera_conf.sh

echo "Downloading EmulationStation config..."
mkdir -p /userdata/system/configs/emulationstation
fetch "${SCRIPTS_BASE_URL}/es_systems_steam.cfg" "/userdata/system/configs/emulationstation/es_systems_steam.cfg"
fetch "${SCRIPTS_BASE_URL}/es_features_steam.cfg" "/userdata/system/configs/emulationstation/es_features_steam.cfg"

# Batocera 44 replaced emulatorlauncher with batocera-launch. Batocera 44 also
# has its own steam system, which this file replaces, so with emulatorlauncher
# no steam game would launch at all.
batocera_major=$(batocera-version 2>/dev/null | grep -o '^[0-9]*')
echo "Batocera version: $(batocera-version 2>/dev/null || echo unknown)"
if [ -n "$batocera_major" ] && [ "$batocera_major" -ge 44 ]; then
    sed -i 's|<command>emulatorlauncher |<command>batocera-launch |' "/userdata/system/configs/emulationstation/es_systems_steam.cfg"
fi

# Use sh emulator so .sh launchers run through configgen (enables videomode, etc.)
BATOCERA_CONF="/userdata/system/batocera.conf"
sed -i '/^steam\.emulator=/d; /^steam\.core=/d' "$BATOCERA_CONF" 2>/dev/null || true
echo "steam.emulator=sh" >> "$BATOCERA_CONF"
echo "steam.core=sh" >> "$BATOCERA_CONF"
# No bezel by default: otherwise Batocera puts its default bezel around
# Steam games. A bezel setting already chosen in ES is kept.
grep -q "^steam\.bezel=" "$BATOCERA_CONF" 2>/dev/null || echo "steam.bezel=none" >> "$BATOCERA_CONF"

echo "Downloading icon..."
wget --show-progress -qO "${INSTALL_DIR}/extra/icon.png" "$ICON_URL"

# Create persistent desktop entry
echo "Creating persistent desktop entry for Steam..."
cat <<EOF > "$PERSISTENT_DESKTOP"
[Desktop Entry]
Version=1.0
Type=Application
Name=Steam
Exec=/userdata/system/add-ons/steam/Launcher
Icon=/userdata/system/add-ons/steam/extra/icon.png
Terminal=false
Categories=Game;batocera.linux;
EOF

chmod +x "$PERSISTENT_DESKTOP"

cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
chmod +x "$DESKTOP_FILE"

# Ensure the desktop entry is always restored at startup
echo "Ensuring Steam desktop entry is restored at startup..."
cat <<EOF > "/userdata/system/configs/steam/restore_desktop_entry.sh"
#!/bin/bash
# Restore Steam desktop entry
if [ ! -f "$DESKTOP_FILE" ]; then
    echo "Restoring Steam desktop entry..."
    cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
    chmod +x "$DESKTOP_FILE"
    echo "Steam desktop entry restored."
else
    echo "Steam desktop entry already exists."
fi
EOF
chmod +x "/userdata/system/configs/steam/restore_desktop_entry.sh"

# Add to startup script
custom_startup="/userdata/system/custom.sh"
if ! grep -q "/userdata/system/configs/steam/restore_desktop_entry.sh" "$custom_startup" 2>/dev/null; then
    echo "Adding Steam restore script to startup..."
    echo "bash \"/userdata/system/configs/steam/restore_desktop_entry.sh\" &" >> "$custom_startup"
fi
if ! grep -q "ensure_steam_batocera_conf.sh" "$custom_startup" 2>/dev/null; then
    echo "Adding Steam batocera.conf ensure to startup..."
    echo "bash \"/userdata/system/add-ons/steam/extra/ensure_steam_batocera_conf.sh\" &" >> "$custom_startup"
fi
chmod +x "$custom_startup"

echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

# Create Big Picture Mode launcher in /userdata/roms/steam
echo "Creating Big Picture Mode launcher..."
mkdir -p /userdata/roms/steam
mkdir -p /userdata/roms/steam/images

cat <<'EOF' > /userdata/roms/steam/Steam_Big_Picture.sh
#!/bin/bash
/userdata/system/add-ons/steam/Launcher "-gamepadui"
EOF
chmod +x /userdata/roms/steam/Steam_Big_Picture.sh

KEYS_URL="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/refs/heads/main/steam/extra/Steam.sh.keys"
# Step 5: Download the key mapping file
echo "Downloading key mapping file..."
curl -L -o "/userdata/roms/steam/Steam_Big_Picture.sh.keys" "$KEYS_URL"
# Download the image
echo "Downloading Steam logo..."
curl -L -o /userdata/roms/steam/images/steamlogo.jpg https://www.pcworld.com/wp-content/uploads/2025/09/Steam-logo-over-a-blurred-background-of-Steam-game-library-1.jpg

echo "Adding logo to Steam entry in gamelist.xml..."
# Add the entry to the steam system's own gamelist, keeping what is already
# in it; skip it on a reinstall, so Big Picture isn't listed twice
steam_gamelist="/userdata/roms/steam/gamelist.xml"
if [ ! -s "${steam_gamelist}" ]; then
  printf '<?xml version="1.0"?>\n<gameList />\n' > "${steam_gamelist}"
fi
if xmlstarlet sel -t -v "//game[path='./Steam_Big_Picture.sh']" "${steam_gamelist}" 2>/dev/null | grep -q .; then
  echo "Steam Big Picture is already in the Steam menu."
else
  xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
    -s "/gameList/game[last()]" -t elem -n "path" -v "./Steam_Big_Picture.sh" \
    -s "/gameList/game[last()]" -t elem -n "name" -v "Steam Big Picture" \
    -s "/gameList/game[last()]" -t elem -n "image" -v "./images/steamlogo.jpg" \
    "${steam_gamelist}" > "${steam_gamelist}.tmp" && mv "${steam_gamelist}.tmp" "${steam_gamelist}"
fi
rm -f "${steam_gamelist}.tmp"

curl http://127.0.0.1:1234/reloadgames

dialog --title "Steam Installed" --msgbox \
"Steam has been installed!\n\nLaunch Steam from the F1 Applications menu, or Big Picture Mode from the Ports menu.\n\n--- Multi-GPU & Nvidia Vulkan ---\nGame launchers now auto-detect the dedicated GPU and apply Nvidia Vulkan fixes on each launch.\n\nIf upgrading from a previous install, delete existing launchers in:\n  /userdata/roms/steam/\nthen re-launch Steam to regenerate them.\n\n--- Non-Steam Game Artwork ---\nTo enable automatic name and artwork lookup for non-Steam shortcuts, get a free API key at:\n  steamgriddb.com/profile/preferences/api\n\nThen save it to:\n  /userdata/system/add-ons/steam/steamgriddb.key" \
24 68
# Finish
killall -9 emulationstation
