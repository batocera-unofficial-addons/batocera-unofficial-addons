#!/bin/bash

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
else
    dialog --title "Lutris" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

# Step 2: Download Lutris
echo "Downloading Lutris..."

mkdir -p /userdata/system/add-ons/lutris
lutris_file="/userdata/system/add-ons/lutris/lutris"

# Download to a temporary file first, before anything installed is touched, so
# a failed download leaves the current Lutris and its data as they were
if ! wget -q --show-progress -O "$lutris_file.new" "https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/lutris.AppImage"; then
    rm -f "$lutris_file.new"
    dialog --title "Lutris" --msgbox "Failed to download Lutris." 8 60
    exit 1
fi

###########################################################
# Migrate data from old build (FlatImage container)       #
###########################################################
# The old build was a FlatImage without the "home" permission, so everything
# Lutris wrote to its home (config, library, runners, wine prefixes in ~/Games)
# lives in the container overlay. Move that home into the new HOME and point
# game configs at the new location.
NEW_HOME="/userdata/system/add-ons/lutris"
CONFIG_DIR="/userdata/system/add-ons/lutris/.lutris.config"
UPPER="$CONFIG_DIR/overlays/upperdir"
MIGRATE_FAILED=0
MIGRATED=0

# Move everything in $1 into $2, merging directories. Never overwrites:
# anything already at the destination is left in the source.
merge_move() {
    local src="$1" dest="$2" entry name
    mkdir -p "$dest" || { MIGRATE_FAILED=1; return; }
    for entry in "$src"/* "$src"/.[!.]* "$src"/..?*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        name="${entry##*/}"
        if [ ! -e "$dest/$name" ] && [ ! -L "$dest/$name" ]; then
            mv "$entry" "$dest/$name" || MIGRATE_FAILED=1
        elif [ -d "$entry" ] && [ ! -L "$entry" ] && [ -d "$dest/$name" ]; then
            merge_move "$entry" "$dest/$name"
        else
            echo "  Skipped (already exists): $dest/$name"
            MIGRATE_FAILED=1
        fi
    done
}

# Old home is /userdata/system (Batocera's HOME) or /home/<user> if the image set its own
for old_home in "$UPPER/userdata/system" "$UPPER"/home/*; do
    [ -d "$old_home/.local/share/lutris" ] || [ -d "$old_home/.config/lutris" ] || continue
    old_path="${old_home#$UPPER}"
    echo "Old Lutris data detected in $old_path — migrating to $NEW_HOME..."
    # Drop overlay whiteouts (char devices meaning "deleted") before moving
    find "$old_home" -type c -delete 2>/dev/null
    merge_move "$old_home" "$NEW_HOME"
    MIGRATED=1

    # Rewrite paths in game configs and the library database
    for yml in "$NEW_HOME"/.local/share/lutris/games/*.yml "$NEW_HOME"/.config/lutris/games/*.yml; do
        [ -f "$yml" ] && sed -i "s#$old_path/#$NEW_HOME/#g" "$yml"
    done
    if [ -f "$NEW_HOME/.local/share/lutris/pga.db" ]; then
        python3 - "$NEW_HOME/.local/share/lutris/pga.db" "$old_path/" "$NEW_HOME/" <<'PYEOF' || MIGRATE_FAILED=1
import sqlite3, sys
con = sqlite3.connect(sys.argv[1])
con.execute("UPDATE games SET directory = replace(directory, ?, ?)", (sys.argv[2], sys.argv[3]))
con.commit()
con.close()
PYEOF
    fi
done

# Remove the old container only if user data was found and all of it moved out
if [ -d "$CONFIG_DIR" ]; then
    if [ "$MIGRATED" -eq 1 ] && [ "$MIGRATE_FAILED" -eq 0 ]; then
        echo "Removing old .lutris.config..."
        rm -rf "$CONFIG_DIR"
    elif [ "$MIGRATED" -eq 1 ]; then
        echo "Not all old data was migrated — .lutris.config kept at $CONFIG_DIR"
    fi
fi

# Old build put a launcher in Ports; Lutris now has its own system
if [ -f /userdata/roms/ports/Lutris.sh ]; then
    echo "Removing old Lutris Ports launcher..."
    rm -f /userdata/roms/ports/Lutris.sh /userdata/roms/ports/Lutris.sh.keys /userdata/roms/ports/images/lutrislogo.jpg
    if [ -f /userdata/roms/ports/gamelist.xml ]; then
        xmlstarlet ed -d "/gameList/game[path='./Lutris.sh']" \
          /userdata/roms/ports/gamelist.xml > /userdata/roms/ports/gamelist.xml.tmp \
          && mv /userdata/roms/ports/gamelist.xml.tmp /userdata/roms/ports/gamelist.xml
    fi
fi
###########################################################

mv -f "$lutris_file.new" "$lutris_file"
chmod a+x /userdata/system/add-ons/lutris/lutris
echo "Lutris marked as executable."

# Create directories
mkdir -p /userdata/system/logs
mkdir -p /userdata/system/configs/lutris
mkdir -p /userdata/system/add-ons/lutris/extra
DESKTOP_FILE="/usr/share/applications/Lutris.desktop"
PERSISTENT_DESKTOP="/userdata/system/configs/lutris/Lutris.desktop"
ICON_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/lutris/extra/icon.png"
INSTALL_DIR="/userdata/system/add-ons/lutris"

# fetch <url> <file>: replaces the file only when the download is complete
fetch() {
    if ! wget --show-progress -qO "$2.new" "$1" || [ ! -s "$2.new" ]; then
        rm -f "${2:?}.new"
        dialog --title "Lutris" --msgbox "Failed to download ${2##*/}. Check your connection and install Lutris again." 8 60
        exit 1
    fi
    mv -f "$2.new" "$2"
}

echo "Downloading Lutris helper scripts..."
SCRIPTS_BASE_URL="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/lutris/extra"
fetch "${SCRIPTS_BASE_URL}/Launcher" "/userdata/system/add-ons/lutris/Launcher"
fetch "${SCRIPTS_BASE_URL}/create-lutris-launchers.sh" "/userdata/system/add-ons/lutris/create-lutris-launchers.sh"

chmod +x /userdata/system/add-ons/lutris/Launcher
chmod +x /userdata/system/add-ons/lutris/create-lutris-launchers.sh

# Use sh emulator so .sh launchers run through configgen (enables videomode, etc.)
BATOCERA_CONF="/userdata/system/batocera.conf"
sed -i '/^lutris\.emulator=/d; /^lutris\.core=/d' "$BATOCERA_CONF" 2>/dev/null || true
echo "lutris.emulator=sh" >> "$BATOCERA_CONF"
echo "lutris.core=sh" >> "$BATOCERA_CONF"
# No bezel by default: otherwise Batocera puts its default bezel around
# Lutris and its games. A bezel setting already chosen in ES is kept.
grep -q "^lutris\.bezel=" "$BATOCERA_CONF" 2>/dev/null || echo "lutris.bezel=none" >> "$BATOCERA_CONF"

echo "Downloading EmulationStation config..."
mkdir -p /userdata/system/configs/emulationstation
fetch "${SCRIPTS_BASE_URL}/es_systems_lutris.cfg" "/userdata/system/configs/emulationstation/es_systems_lutris.cfg"
fetch "${SCRIPTS_BASE_URL}/es_features_lutris.cfg" "/userdata/system/configs/emulationstation/es_features_lutris.cfg"

# Batocera 44 replaced emulatorlauncher with batocera-launch
batocera_major=$(batocera-version 2>/dev/null | grep -o '^[0-9]*')
echo "Batocera version: $(batocera-version 2>/dev/null || echo unknown)"
if [ -n "$batocera_major" ] && [ "$batocera_major" -ge 44 ]; then
    sed -i 's|<command>emulatorlauncher |<command>batocera-launch |' "/userdata/system/configs/emulationstation/es_systems_lutris.cfg"
fi

echo "Downloading icon..."
wget --show-progress -qO "${INSTALL_DIR}/extra/icon.png" "$ICON_URL"

# Create persistent desktop entry
echo "Creating persistent desktop entry for Lutris..."
cat <<EOF > "$PERSISTENT_DESKTOP"
[Desktop Entry]
Version=1.0
Type=Application
Name=Lutris
Exec=/userdata/system/add-ons/lutris/Launcher
Icon=/userdata/system/add-ons/lutris/extra/icon.png
Terminal=false
Categories=Game;batocera.linux;
EOF

chmod +x "$PERSISTENT_DESKTOP"

cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
chmod +x "$DESKTOP_FILE"

# Ensure the desktop entry is always restored at startup
echo "Ensuring Lutris desktop entry is restored at startup..."
cat <<EOF > "/userdata/system/configs/lutris/restore_desktop_entry.sh"
#!/bin/bash
if [ ! -f "$DESKTOP_FILE" ]; then
    cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
    chmod +x "$DESKTOP_FILE"
fi
EOF
chmod +x "/userdata/system/configs/lutris/restore_desktop_entry.sh"

# Add to startup script
custom_startup="/userdata/system/custom.sh"
if ! grep -q "configs/lutris/restore_desktop_entry" "$custom_startup" 2>/dev/null; then
    echo "Adding Lutris restore script to startup..."
    echo "bash \"/userdata/system/configs/lutris/restore_desktop_entry.sh\" &" >> "$custom_startup"
fi
chmod +x "$custom_startup"

echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

# Create launchers in the Lutris system
echo "Creating Lutris system launchers..."
mkdir -p /userdata/roms/lutris/images

# LutrisView (big picture mode)
cat <<'EOF' > "/userdata/roms/lutris/LutrisView.sh"
#!/bin/bash
/userdata/system/add-ons/lutris/Launcher "-lutrisview"
EOF
chmod +x "/userdata/roms/lutris/LutrisView.sh"

echo "Downloading Lutris logo..."
curl -L -o /userdata/roms/lutris/images/lutrislogo.jpg \
    https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/lutris/extra/logo.jpg

# Delete the old entry first, so a reinstall doesn't add a second one
echo "Adding LutrisView to gamelist.xml..."
if [[ ! -f /userdata/roms/lutris/gamelist.xml ]]; then
    echo '<?xml version="1.0" encoding="UTF-8"?>' > /userdata/roms/lutris/gamelist.xml
    echo '<gameList>' >> /userdata/roms/lutris/gamelist.xml
    echo '</gameList>' >> /userdata/roms/lutris/gamelist.xml
fi
xmlstarlet ed \
  -d "/gameList/game[path='./LutrisView.sh']" \
  -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./LutrisView.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "LutrisView" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/lutrislogo.jpg" \
  /userdata/roms/lutris/gamelist.xml > /userdata/roms/lutris/gamelist.xml.tmp \
  && mv /userdata/roms/lutris/gamelist.xml.tmp /userdata/roms/lutris/gamelist.xml

curl http://127.0.0.1:1234/reloadgames

dialog --title "Lutris Installed" --msgbox \
"Lutris has been installed!\n\nLaunch Lutris from the F1 Applications menu or the Lutris system.\nUse LutrisView for a controller-friendly big picture interface.\n\n--- Multi-GPU & Nvidia Vulkan ---\nLutris auto-detects the dedicated GPU and applies Nvidia Vulkan fixes on each launch." \
14 60

# Finish
killall -9 emulationstation
