#!/usr/bin/env bash

# Variables
APPNAME="Sandtrix"
APPDIR="/userdata/system/add-ons/sandtrix"
ZIP_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/sandtrix/extra/Sandtrix_3.0_LINUX.tar.gz"
ZIP_PATH="$APPDIR/Sandtrix_3.0_LINUX.tar.gz"
PORT_SCRIPT="/userdata/roms/ports/Sandtrix.sh"
ICON_PATH="/userdata/roms/ports/images/sandtrix-logo.png"
LOGO_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/sandtrix/extra/sandtrix-logo.png"
GAMELIST="/userdata/roms/ports/gamelist.xml"

SAVE_DIR="$APPDIR/save"
JAR_NAME="sandtrix-1.0-SNAPSHOT-jar-with-dependencies.jar"

# Step 1: Check the architecture
# The game (a libGDX jar) carries x86_64 and arm64 natives. The bundled Java
# (jre/) and the Sandtrix launcher in the archive are x86_64 only, so on
# aarch64 jre/ is replaced with the same Java (Temurin 22 JRE) for ARM and the
# game is started with java directly.
arch=$(uname -m)
if [ "$arch" == "x86_64" ]; then
  JRE_URL=""
elif [ "$arch" == "aarch64" ]; then
  JRE_URL="https://api.adoptium.net/v3/binary/latest/22/ga/linux/aarch64/jre/hotspot/normal/eclipse"
else
  dialog --title "$APPNAME" --msgbox "$APPNAME is not available for your architecture ($arch). It needs x86_64 or aarch64." 8 60
  exit 1
fi

# Step 2: Install (or replace) the game files
# The game keeps saves, settings and high scores in $SAVE_DIR. A reinstall
# only replaces the program files, so they are kept.
echo "Downloading and setting up $APPNAME..."
mkdir -p "$APPDIR"

# Download the archive
curl -fL -o "$ZIP_PATH" "$ZIP_URL"
if [ $? -ne 0 ] || ! tar -tzf "$ZIP_PATH" | grep -q "$JAR_NAME"; then
  rm -f "$ZIP_PATH"
  dialog --title "$APPNAME" --msgbox "Failed to download $APPNAME." 8 60
  exit 1
fi

# aarch64: the ARM Java, downloaded before anything installed is removed
if [ -n "$JRE_URL" ]; then
  echo "Downloading Java for $arch..."
  JRE_PATH="$APPDIR/jre-$arch.tar.gz"
  if ! curl -fL -o "$JRE_PATH" "$JRE_URL" || ! tar -tzf "$JRE_PATH" >/dev/null; then
    rm -f "$JRE_PATH" "$ZIP_PATH"
    dialog --title "$APPNAME" --msgbox "Failed to download Java for $arch." 8 60
    exit 1
  fi
fi

# Remove the previous program files (not save/)
rm -rf "$APPDIR/jre"
rm -f "$APPDIR/Sandtrix" "$APPDIR/Sandtrix.json" "$APPDIR/$JAR_NAME"

# Extract the tar.gz file
if ! tar -xzf "$ZIP_PATH" -C "$APPDIR"; then
  rm -f "$ZIP_PATH"
  dialog --title "$APPNAME" --msgbox "Failed to extract $APPNAME. Check the free space and install it again." 8 60
  exit 1
fi

# Remove the archive after extraction
rm -f "$ZIP_PATH"

# aarch64: swap the bundled x86_64 Java for the ARM one
if [ -n "$JRE_URL" ]; then
  rm -rf "$APPDIR/jre"
  mkdir -p "$APPDIR/jre"
  if ! tar -xzf "$JRE_PATH" --strip-components=1 -C "$APPDIR/jre" || [ ! -x "$APPDIR/jre/bin/java" ]; then
    rm -f "$JRE_PATH"
    dialog --title "$APPNAME" --msgbox "Failed to extract Java for $arch." 8 60
    exit 1
  fi
  rm -f "$JRE_PATH"
fi

echo "$APPNAME setup completed."
[ -d "$SAVE_DIR" ] && echo "Kept your saves and high scores in $SAVE_DIR."

# Step 3: Create the ports script using EOF
mkdir -p "$(dirname "$PORT_SCRIPT")"  # Ensure the ports directory exists
mkdir -p "$(dirname "$ICON_PATH")"   # Ensure the images directory exists

# The game writes save/ in its working directory, so start it from $APPDIR.
if [ "$arch" == "x86_64" ]; then
cat << EOF > $PORT_SCRIPT
#!/bin/bash
cd "$APPDIR" || exit 1
DISPLAY=:0.0 "$APPDIR/Sandtrix"
EOF
else
# Same Java options as Sandtrix.json (read by the x86_64 launcher), minus ZGC,
# which reserves more address space than some ARM kernels allow.
cat << EOF > $PORT_SCRIPT
#!/bin/bash
cd "$APPDIR" || exit 1
DISPLAY=:0.0 "$APPDIR/jre/bin/java" -Xmx4G -cp "$APPDIR/$JAR_NAME" net.mslivo.desktop.LauncherMain
EOF
fi

chmod +x $PORT_SCRIPT

# Step 4: Download the icon
echo "Downloading Sandtrix logo..."
curl -L -o "$ICON_PATH" "$LOGO_URL"

# Step 6: Add Sandtrix entry to gamelist.xml
echo "Updating gamelist.xml..."
if [ ! -f "$GAMELIST" ]; then
  echo '<?xml version="1.0" encoding="UTF-8"?><gameList></gameList>' > "$GAMELIST"
fi
# -d drops an entry left by an earlier install, so a reinstall doesn't add a second one
xmlstarlet ed -d "/gameList/game[path='./Sandtrix.sh']" \
  -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./Sandtrix.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "$APPNAME" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/sandtrix-logo.png" \
  "$GAMELIST" > "${GAMELIST}.tmp" && mv "${GAMELIST}.tmp" "$GAMELIST"

# Step 7: Refresh the Ports menu
echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

echo "$APPNAME port setup completed. You can now access Sandtrix through Ports!"
