#!/usr/bin/env bash

# Variables
APPNAME="CS Portable"
APPDIR="/userdata/system/add-ons/csportable"
ZIP_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/csportable/extra/CS-Portable-2023.zip"
STAGE_DIR="/userdata/system/add-ons/.csportable-tmp"
ZIP_PATH="$STAGE_DIR/CS-Portable-2023.zip"
PORT_SCRIPT="/userdata/roms/ports/CSPortable.sh"
ICON_PATH="/userdata/roms/ports/images/cs-portable-logo.jpg"
LOGO_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/csportable/extra/cs-portable-logo.jpg"
GAMELIST="/userdata/roms/ports/gamelist.xml"

fail() {
  rm -rf "$STAGE_DIR"
  dialog --title "$APPNAME" --msgbox "$1" 8 60
  exit 1
}

# Step 2: Download and unpack next to the installed game, so a failed download
# leaves it working
echo "Downloading and setting up $APPNAME..."
rm -rf "$STAGE_DIR"
mkdir -p "$STAGE_DIR/new"
curl -fL -o "$ZIP_PATH" "$ZIP_URL" || fail "Failed to download $APPNAME."
unzip -q "$ZIP_PATH" -d "$STAGE_DIR/new" || fail "Failed to extract $APPNAME."
[[ -f "$STAGE_DIR/new/CS Portable" && -d "$STAGE_DIR/new/CS Portable_Data" ]] || fail "The $APPNAME download is incomplete."

# Replace the program files only
mkdir -p "$APPDIR"
rm -rf "$APPDIR/CS Portable_Data"
mv -f "$STAGE_DIR/new"/* "$APPDIR/" || fail "Failed to install $APPNAME."
rm -rf "$STAGE_DIR"
echo "$APPNAME setup completed."

# Step 3: Create the ports script using EOF
mkdir -p "$(dirname "$PORT_SCRIPT")"  # Ensure the ports directory exists
mkdir -p "$(dirname "$ICON_PATH")"   # Ensure the images directory exists

cat << EOF > $PORT_SCRIPT
#!/bin/bash
DISPLAY=:0.0 "$APPDIR/CS Portable"
EOF

chmod +x $PORT_SCRIPT

# Step 4: Download the icon
echo "Downloading CS Portable logo..."
curl -L -o "$ICON_PATH" "$LOGO_URL"

# Step 6: Add CS Portable entry to gamelist.xml
echo "Updating gamelist.xml..."
xmlstarlet ed -d "/gameList/game[path='./CSPortable.sh']" -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./CSPortable.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "$APPNAME" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/cs-portable-logo.jpg" \
  "$GAMELIST" > "${GAMELIST}.tmp" && mv "${GAMELIST}.tmp" "$GAMELIST"

# Step 7: Refresh the Ports menu
echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

echo "$APPNAME port setup completed. You can now access CS Portable through Ports!"
