#!/bin/bash

# Define your variables for easy customization
URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/Space_Quest_3d.wsquashfs"
KEYS_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/windows/extra/Space_Quest_3d.wsquashfs.keys"  # Leave empty if no keys file is needed
DEST_DIR="/userdata/roms/windows"
MESSAGE="SQ3D- Needs Enable DXVK in adv. settings before running"  # Leave empty if no message is needed
GAME_LIST="/userdata/roms/windows/gamelist.xml"
APP_NAME="Space Quest 3D"
LOGO_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/windows/extra/sq3d.jpg"
LOGO_PATH="/userdata/roms/windows/images/sq3d-logo.jpg"

# Ensure destination directory exists
mkdir -p "$DEST_DIR"
mkdir -p "$(dirname "$LOGO_PATH")"

# Download the main .wsquashfs file
wget -q --show-progress -O "$DEST_DIR/$(basename "$URL").new" "$URL" && mv -f "$DEST_DIR/$(basename "$URL").new" "$DEST_DIR/$(basename "$URL")"
if [[ $? -ne 0 ]]; then
  rm -f "$DEST_DIR/$(basename "$URL").new"
  dialog --title "$APP_NAME" --msgbox "Error downloading $URL" 8 60
  exit 1
fi

# Download the keys file if KEYS_URL is provided and accessible
if [[ -n "$KEYS_URL" ]]; then
  if wget --spider "$KEYS_URL" 2>/dev/null; then
    wget -O "$DEST_DIR/$(basename "$KEYS_URL")" "$KEYS_URL"
  else
    echo "No keys file found at $KEYS_URL. Skipping download."
  fi
fi

# Show message using dialog if MESSAGE is set
if [[ -n "$MESSAGE" ]]; then
  dialog --msgbox "$MESSAGE" 6 50
fi

curl http://127.0.0.1:1234/reloadgames

# Ensure the gamelist.xml exists
if [ ! -f "/userdata/roms/windows/gamelist.xml" ]; then
    echo '<?xml version="1.0" encoding="UTF-8"?><gameList></gameList>' > "/userdata/roms/windows/gamelist.xml"
fi

# Add game entry to gamelist.xml
if [[ -f "$GAME_LIST" ]]; then
# Download the logo
echo "Downloading $APP_NAME logo..."
curl -L -o "$LOGO_PATH" "$LOGO_URL"
echo "Adding $APP_NAME entry to gamelist.xml (replacing any existing one)..."
xmlstarlet ed -d "/gameList/game[path='./Space_Quest_3d.wsquashfs']" \
  -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./Space_Quest_3d.wsquashfs" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "$APP_NAME" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/sq3d-logo.jpg" \
  "$GAME_LIST" > "$GAME_LIST.tmp" && mv "$GAME_LIST.tmp" "$GAME_LIST"
curl http://127.0.0.1:1234/reloadgames
  
  # Reload game list
  curl http://127.0.0.1:1234/reloadgames
else
  echo "Game list file not found: $GAME_LIST"
fi

# Clear dialog box after execution
clear
