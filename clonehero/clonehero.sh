#!/bin/bash
# BATOCERA ADD-ONS INSTALLER

# Define app information
APPNAME="CloneHero"
APPDIR="/userdata/system/add-ons/${APPNAME,,}"

# Find whichever asset name exists in this release
ASSETS=$(curl -s "https://api.github.com/repos/clonehero-game/releases/releases/latest" | grep '"browser_download_url"' | cut -d'"' -f4)

if echo "$ASSETS" | grep -q "clonehero-linux.tar.xz"; then
    APPLINK=$(echo "$ASSETS" | grep "clonehero-linux.tar.xz")
    TARFLAGS="-xJf"
elif echo "$ASSETS" | grep -q "Linux.x86_64-Standalone.tar"; then
    APPLINK=$(echo "$ASSETS" | grep "Linux.x86_64-Standalone.tar")
    TARFLAGS="-xf"
else
    echo "No recognised CloneHero Linux release asset found." >&2
    exit 1
fi

# Prepare installation directories
mkdir -p "$APPDIR/extra"
rm -rf "$APPDIR/*"

# Download and extract
TEMP_DIR="/tmp/${APPNAME,,}_download"
mkdir -p "$TEMP_DIR"
cd "$TEMP_DIR"
wget -q --show-progress -O "clonehero.tar" "$APPLINK"
tar $TARFLAGS "clonehero.tar" -C "$APPDIR" --strip-components=1
chmod +x "$APPDIR/${APPNAME,,}" 2>/dev/null || chmod +x "$APPDIR/CloneHero" 2>/dev/null
rm -rf "$TEMP_DIR"

# Detect correct binary name
if [[ -f "$APPDIR/CloneHero" ]]; then
    BINARY="$APPDIR/CloneHero"
else
    BINARY="$APPDIR/${APPNAME,,}"
fi

# Define launcher command
COMMAND='sysctl -w vm.max_map_count=2097152; ulimit -H -n 819200; ulimit -S -n 819200; ulimit -H -l 61634; ulimit -S -l 61634; ulimit -H -s 61634; ulimit -S -s 61634; mkdir '$APPDIR'/home 2>/dev/null; mkdir '$APPDIR'/config 2>/dev/null; mkdir '$APPDIR'/roms 2>/dev/null; HOME='$APPDIR'/home XDG_CONFIG_HOME='$APPDIR'/config XDG_DATA_HOME='$APPDIR'/home XDG_CURRENT_DESKTOP=XFCE DESKTOP_SESSION=XFCE DISPLAY=:0.0 '$BINARY' ${@} &'

# Create launcher script
LAUNCHER="$APPDIR/Launcher"
cat > "$LAUNCHER" << 'LAUNCHEREOF'
#!/bin/bash
~/add-ons/.dep/mousemove.sh 2>/dev/null
LAUNCHEREOF
echo "$COMMAND" >> "$LAUNCHER"
cat >> "$LAUNCHER" << 'LAUNCHEREOF'
CLONE_PID=$!

# Wait for Clone Hero window to appear (up to 60s)
for i in $(seq 1 120); do
    xdotool search --name "Clone Hero" >/dev/null 2>&1 && break
    sleep 0.5
done

# Block until window is gone
while xdotool search --name "Clone Hero" >/dev/null 2>&1; do
    sleep 1
done

wait $CLONE_PID 2>/dev/null
LAUNCHEREOF
chmod +x "$LAUNCHER"

# Create application shortcut
SHORTCUT="$APPDIR/extra/${APPNAME,,}.desktop"
echo "[Desktop Entry]" > "$SHORTCUT"
echo "Version=1.0" >> "$SHORTCUT"
echo "Icon=$APPDIR/extra/icon.png" >> "$SHORTCUT"
echo "Exec=$LAUNCHER" >> "$SHORTCUT"
echo "Terminal=false" >> "$SHORTCUT"
echo "Type=Application" >> "$SHORTCUT"
echo "Categories=Game;batocera.linux;" >> "$SHORTCUT"
echo "Name=$APPNAME" >> "$SHORTCUT"
cp "$SHORTCUT" "/usr/share/applications/${APPNAME,,}.desktop"

# Create Ports script
PORT_SCRIPT="/userdata/roms/ports/${APPNAME}.sh"
echo "#!/bin/bash" > "$PORT_SCRIPT"
echo "killall -9 ${APPNAME,,}" >> "$PORT_SCRIPT"
echo "$LAUNCHER" >> "$PORT_SCRIPT"
chmod +x "$PORT_SCRIPT"

# Add startup script
STARTUP_SCRIPT="$APPDIR/extra/startup"
echo "#!/usr/bin/env bash" > "$STARTUP_SCRIPT"
echo "cp $SHORTCUT /usr/share/applications/ 2>/dev/null" >> "$STARTUP_SCRIPT"
chmod +x "$STARTUP_SCRIPT"

# Ensure startup script runs at boot
CUSTOM_SH="/userdata/system/custom.sh"
if ! grep -Fxq "$STARTUP_SCRIPT" "$CUSTOM_SH"; then
    echo "$STARTUP_SCRIPT" >> "$CUSTOM_SH"
fi
chmod +x "$CUSTOM_SH"

# Refresh Ports menu
curl http://127.0.0.1:1234/reloadgames

# Download Clone Hero logo
LOGO_PATH="/userdata/roms/ports/images/CloneHero_Logo.png"
ICON_PATH="$APPDIR/extra/icon.png"
curl -Ls -o "$ICON_PATH" "https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/clonehero/extra/icon.png"
curl -Ls -o "$LOGO_PATH" "https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/clonehero/extra/cloneherologo.png"

# Add logo to gamelist.xml
# Skip the entry on an update, so it isn't listed twice
[ -f /userdata/roms/ports/gamelist.xml ] || printf '<?xml version="1.0"?>\n<gameList/>\n' > /userdata/roms/ports/gamelist.xml
if ! grep -qF "./CloneHero.sh<" /userdata/roms/ports/gamelist.xml; then
    xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
        -s "/gameList/game[last()]" -t elem -n "path" -v "./CloneHero.sh" \
        -s "/gameList/game[last()]" -t elem -n "name" -v "Clone Hero" \
        -s "/gameList/game[last()]" -t elem -n "image" -v "./images/CloneHero_Logo.png" \
        /userdata/roms/ports/gamelist.xml > /userdata/roms/ports/gamelist.xml.tmp && mv /userdata/roms/ports/gamelist.xml.tmp /userdata/roms/ports/gamelist.xml
fi

curl http://127.0.0.1:1234/reloadgames

exit 0
