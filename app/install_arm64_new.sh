#!/bin/bash

# Reject unsupported operating systems before any installation changes.
if [ ! -f /usr/share/batocera/batocera.version ] ||
   [ ! -s /usr/share/batocera/batocera.version ] ||
   [ ! -f /usr/share/batocera/batocera.arch ] ||
   [ ! -s /usr/share/batocera/batocera.arch ] ||
   [ ! -f /usr/bin/batocera-settings-get ] ||
   [ ! -x /usr/bin/batocera-settings-get ] ||
   [ ! -f /usr/bin/batocera-save-overlay ] ||
   [ ! -x /usr/bin/batocera-save-overlay ]; then
    echo "ERROR: BUA is only supported on Batocera Linux." >&2
    exit 1
fi

set -euo pipefail

# URL of the script to download
SCRIPT_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/app/symlinks.sh"  # URL for symlink_manager.sh
BATOCERA_ADDONS_URL="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/refs/heads/main/app/BUA_arm64.sh"  # URL for batocera-unofficial-addons.sh
BATOCERA_ADDONS_LOGO_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/app/extra/batocera-unofficial-addons.png"
BATOCERA_ADDONS_WHEEL_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/app/extra/batocera-unofficial-addons-wheel.png"
XMLSTARLET_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/app/xmlstarlet-arm64"  # URL for xmlstarlet
BUA_CLI_URL="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/bua_cli.py"  # URL for the bua command-line tool


# Destination path to download the script
DOWNLOAD_DIR="/userdata/system/services/"
SCRIPT_NAME="symlink_manager.sh"
SCRIPT_PATH="$DOWNLOAD_DIR/$SCRIPT_NAME"

# Destination path for batocera-unofficial-addons.sh and keys.txt
ROM_PORTS_DIR="/userdata/roms/ports"
BATOCERA_ADDONS_PATH="$ROM_PORTS_DIR/bua.sh"

mkdir -p "$DOWNLOAD_DIR"
mkdir -p "/userdata/system/add-ons"

# Step 1: Download the symlink manager script
echo "Downloading the symlink manager script from $SCRIPT_URL..."
curl -fLs -o "$SCRIPT_PATH" "$SCRIPT_URL"

# Check if the download was successful
if [ ! -s "$SCRIPT_PATH" ]; then
    echo "Failed to download the symlink manager script. Exiting."
    exit 1
fi

# Download base dependencies
curl -fLs https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/refs/heads/main/app/dep_arm64.sh | bash

# Step 2: Remove the .sh extension
SCRIPT_WITHOUT_EXTENSION="${SCRIPT_PATH%.sh}"
mv "$SCRIPT_PATH" "$SCRIPT_WITHOUT_EXTENSION"

# Step 3: Make the symlink manager script executable
chmod +x "$SCRIPT_WITHOUT_EXTENSION"

# Step 4: Enable the batocera-unofficial-addons-symlinks service
echo "Enabling batocera-unofficial-addons-symlinks service..."
batocera-services enable symlink_manager

# Step 5: Start the batocera-unofficial-addons-symlinks service
echo "Starting batocera-unofficial-addons-symlinks service..."
batocera-services start symlink_manager &>/dev/null &

# Batocera's Wayland desktop (labwc, Batocera 44+): window rules so add-ons
# open full screen or with a title bar, as they do on X11/Openbox. Not
# needed (and not installed) on Openbox. The BUA app keeps them up to date.
if [ -f /usr/share/labwc/rc.xml ]; then
    echo "Setting up window rules for Batocera's Wayland desktop..."
    BUA_RAW="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app"
    mkdir -p /userdata/system/services /userdata/system/add-ons/bua
    if curl -fsL -o /userdata/system/services/bua_window_rules "$BUA_RAW/bua_window_rules"         && curl -fsL -o /userdata/system/add-ons/bua/window_rules.txt "$BUA_RAW/window_rules.txt"; then
        chmod +x /userdata/system/services/bua_window_rules
        batocera-services enable bua_window_rules
        batocera-services start bua_window_rules &>/dev/null &
    else
        echo "Could not download the window rules; the BUA app will add them later."
    fi
fi

# Step 6: Download batocera-unofficial-addons.sh
echo "Downloading Batocera Unofficial Add-Ons Launcher from $BATOCERA_ADDONS_URL..."
curl -fLs -o "$BATOCERA_ADDONS_PATH" "$BATOCERA_ADDONS_URL"

# Check if the download was successful
if [ ! -s "$BATOCERA_ADDONS_PATH" ]; then
    echo "Failed to download batocera-unofficial-addons.sh. Exiting."
    exit 1
fi

# Step 7: Make batocera-unofficial-addons.sh executable
chmod +x "$BATOCERA_ADDONS_PATH"

# Step 11: Download xmlstarlet
XMLSTARLET_DEST=/userdata/system/add-ons/.dep/xmlstarlet
echo "Downloading xmlstarlet from $XMLSTARLET_URL..."
curl -fLs -o "$XMLSTARLET_DEST" "$XMLSTARLET_URL"

# Check if download was successful
if [ ! -s "$XMLSTARLET_DEST" ]; then
    echo "Failed to download xmlstarlet. Exiting."
    exit 1
fi

# Make xmlstarlet executable
chmod +x "$XMLSTARLET_DEST"

# Step: Symlink xmlstarlet to /usr/bin
echo "Creating symlink for xmlstarlet in /usr/bin..."
ln -sf "$XMLSTARLET_DEST" /usr/bin/xmlstarlet

echo "xmlstarlet has been installed and symlinked to /usr/bin."

# Step: Download the bua command-line tool. symlink_manager links it into
# /usr/bin at boot; link it now so it works straight away.
BUA_CLI_DEST="/userdata/system/add-ons/bua/bin/bua"
echo "Downloading the bua command-line tool from ${BUA_CLI_URL}..."
mkdir -p "$(dirname "${BUA_CLI_DEST}")"
curl -fLs -o "${BUA_CLI_DEST}" "${BUA_CLI_URL}"

if [ ! -s "${BUA_CLI_DEST}" ]; then
    echo "Failed to download the bua command-line tool. Exiting."
    exit 1
fi

chmod +x "${BUA_CLI_DEST}"
ln -sf "${BUA_CLI_DEST}" /usr/bin/bua

mkdir -p "/userdata/roms/ports/images"
# Step 10: Refresh the Ports menu
echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

# Ensure the gamelist.xml exists
if [ ! -f "/userdata/roms/ports/gamelist.xml" ]; then
    echo '<?xml version="1.0" encoding="UTF-8"?><gameList></gameList>' > "/userdata/roms/ports/gamelist.xml"
fi

# Download the logo image
echo "Downloading Batocera Unofficial Add-ons logo from $BATOCERA_ADDONS_LOGO_URL..."
BATOCERA_ADDONS_LOGO_DEST="/userdata/roms/ports/images/BatoceraUnofficialAddons.png"
curl -fLs -o "$BATOCERA_ADDONS_LOGO_DEST" "$BATOCERA_ADDONS_LOGO_URL"

# Check if download was successful
if [ ! -s "$BATOCERA_ADDONS_LOGO_DEST" ]; then
    echo "Failed to download logo. Exiting."
    exit 1
fi

# Download the wheel image
echo "Downloading Batocera Unofficial Add-ons wheel image from $BATOCERA_ADDONS_WHEEL_URL..."
BATOCERA_ADDONS_WHEEL_DEST="/userdata/roms/ports/images/BatoceraUnofficialAddons_Wheel.png"
curl -fLs -o "$BATOCERA_ADDONS_WHEEL_DEST" "$BATOCERA_ADDONS_WHEEL_URL"
if [ ! -s "$BATOCERA_ADDONS_WHEEL_DEST" ]; then
    echo "Failed to download wheel image. Exiting."
    exit 1
fi

echo "Adding logo and wheel images to Batocera Unofficial Add-ons entry in gamelist.xml..."
xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./bua.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "Batocera Unofficial Add-Ons Installer" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/BatoceraUnofficialAddons.png" \
  -s "/gameList/game[last()]" -t elem -n "marquee" -v "./images/BatoceraUnofficialAddons_Wheel.png" \
  /userdata/roms/ports/gamelist.xml > /userdata/roms/ports/gamelist.xml.tmp && mv /userdata/roms/ports/gamelist.xml.tmp /userdata/roms/ports/gamelist.xml


curl http://127.0.0.1:1234/reloadgames

# Add to startup script
CUSTOM_STARTUP_SCRIPT="/userdata/system/custom.sh"

# Create file if it doesn't exist
if [ ! -f "$CUSTOM_STARTUP_SCRIPT" ]; then
    touch "$CUSTOM_STARTUP_SCRIPT"
fi

# Append modprobe line if not already present
if ! grep -q "modprobe fuse" "$CUSTOM_STARTUP_SCRIPT"; then
    echo "Adding FUSE to startup..."
    echo "modprobe fuse &" >> "$CUSTOM_STARTUP_SCRIPT"
fi

# Ensure it's executable
chmod +x "$CUSTOM_STARTUP_SCRIPT"

modprobe fuse

# Install BUA Python hook (enables add-on configgen generators)
echo "Installing BUA Python hook..."
# Python's per-user site-packages as EmulationStation sees it (HOME=/userdata/system);
# the folder is named after the Python version, which changes between Batocera releases
USERCUSTOMIZE_DIR=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())' 2>/dev/null)
[ -n "$USERCUSTOMIZE_DIR" ] || USERCUSTOMIZE_DIR="/userdata/system/.local/lib/python3.12/site-packages"
mkdir -p "$USERCUSTOMIZE_DIR"
curl -fLs -o "$USERCUSTOMIZE_DIR/usercustomize.py" \
    "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/usercustomize.py"

echo
echo "Installation complete! You can now launch Batocera Unofficial Add-Ons from the Ports menu."
