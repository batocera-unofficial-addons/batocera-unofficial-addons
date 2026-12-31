#!/bin/bash

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    appimage_url=$(curl -s https://api.github.com/repos/srevinsaju/Firefox-AppImage/releases/tags/firefox-nightly | jq -r ".assets[] | select(.name | endswith(\"x86_64.AppImage\")) | .browser_download_url")
else
    dialog --title "Firefox" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

# Step 2: Download the AppImage
echo "Downloading Firefox AppImage from $appimage_url..."
mkdir -p /userdata/system/add-ons/firefox/extra
wget -q --show-progress -O /userdata/system/add-ons/firefox/Firefox.AppImage "$appimage_url"

if [ $? -ne 0 ]; then
    dialog --title "Firefox" --msgbox "Failed to download Firefox AppImage." 8 60
    exit 1
fi

chmod a+x /userdata/system/add-ons/firefox/Firefox.AppImage
echo "Firefox AppImage downloaded and marked as executable."

# Create persistent log directory
mkdir -p /userdata/system/logs

# Step 3: Create the Firefox Script
echo "Creating Firefox script in Ports..."
mkdir -p /userdata/roms/ports
cat << 'EOF' > /userdata/roms/ports/Firefox.sh
#!/bin/bash

# Environment setup
export $(cat /proc/1/environ | tr '\0' '\n')
export DISPLAY=:0.0
export HOME="/userdata/system/add-ons/firefox"

# Directories and file paths
app_dir="/userdata/system/add-ons/firefox"
app_image="${app_dir}/Firefox.AppImage"
log_dir="/userdata/system/logs"
log_file="${log_dir}/firefox.log"

# Ensure log directory exists
mkdir -p "${log_dir}"

# Append all output to the log file
exec &> >(tee -a "$log_file")
echo "$(date): Launching Firefox"

# Wayland (labwc, Batocera 44 and later): Batocera's window rules remove the
# title bar from every app, which leaves Firefox with only a close button.
# Give Firefox labwc's title bar (minimize, maximize, close) and open it
# maximized. Batocera rewrites rc.xml at every boot, so this runs each launch.
labwc_rc="/userdata/system/.config/labwc/rc.xml"
if [ -f "${labwc_rc}" ] && pgrep -x labwc >/dev/null \
    && ! grep -q 'identifier="firefox\*"' "${labwc_rc}"; then
    xmlstarlet ed -L \
        -s "/labwc_config/windowRules" -t elem -n "windowRule" -v "" \
        -s "/labwc_config/windowRules/windowRule[last()]" -t attr -n "identifier" -v "firefox*" \
        -s "/labwc_config/windowRules/windowRule[last()]" -t attr -n "serverDecoration" -v "yes" \
        -s "/labwc_config/windowRules/windowRule[last()]" -t elem -n "action" -v "" \
        -s "/labwc_config/windowRules/windowRule[last()]/action" -t attr -n "name" -v "Maximize" \
        "${labwc_rc}" \
        && LABWC_PID=$(pgrep -o -x labwc) labwc --reconfigure
fi

# Launch Firefox AppImage
if [ -x "${app_image}" ]; then
    cd "${app_dir}"
    ./Firefox.AppImage --no-sandbox --test-type "$@" > "${log_file}" 2>&1
    echo "Firefox exited."
else
    echo "Firefox.AppImage not found or not executable."
    exit 1
fi
EOF

chmod +x /userdata/roms/ports/Firefox.sh

APPNAME="Firefox"
DESKTOP_FILE="/usr/share/applications/${APPNAME}.desktop"
PERSISTENT_DESKTOP="/userdata/system/configs/${APPNAME,,}/${APPNAME}.desktop"
ICON_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/${APPNAME,,}/extra/icon.png"

mkdir -p "/userdata/system/configs/${APPNAME,,}"
mkdir -p "/userdata/system/add-ons/${APPNAME,,}/extra"

echo "Downloading icon..."
wget --show-progress -qO "/userdata/system/add-ons/${APPNAME,,}/extra/icon.png" "$ICON_URL"

# Create persistent desktop entry
echo "Creating persistent desktop entry for ${APPNAME}..."
cat <<EOF > "$PERSISTENT_DESKTOP"
[Desktop Entry]
Version=1.0
Type=Application
Name=${APPNAME}
Exec=/userdata/roms/ports/${APPNAME}.sh
Icon=/userdata/system/add-ons/${APPNAME,,}/extra/icon.png
Terminal=false
Categories=Game;batocera.linux;
EOF

chmod +x "$PERSISTENT_DESKTOP"

cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
chmod +x "$DESKTOP_FILE"

# Ensure the desktop entry is always restored to /usr/share/applications
echo "Ensuring ${APPNAME} desktop entry is restored at startup..."
RESTORE_SCRIPT="/userdata/system/configs/${APPNAME,,}/restore_desktop_entry.sh"

cat <<EOF > "$RESTORE_SCRIPT"
#!/bin/bash
# Restore ${APPNAME} desktop entry
if [ ! -f "$DESKTOP_FILE" ]; then
    echo "Restoring ${APPNAME} desktop entry..."
    cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
    chmod +x "$DESKTOP_FILE"
    echo "${APPNAME} desktop entry restored."
else
    echo "${APPNAME} desktop entry already exists."
fi
EOF

chmod +x "$RESTORE_SCRIPT"

# Add to startup script
CUSTOM_STARTUP="/userdata/system/custom.sh"

if ! grep -q "$RESTORE_SCRIPT" "$CUSTOM_STARTUP"; then
    echo "Adding ${APPNAME} restore script to startup..."
    echo "bash \"$RESTORE_SCRIPT\" &" >> "$CUSTOM_STARTUP"
fi

chmod +x "$CUSTOM_STARTUP"

# Step 4: Refresh the Ports menu
echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

# Download the image
echo "Downloading Firefox logo..."
curl -L -o /userdata/roms/ports/images/firefox-logo.png https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/firefox/extra/firefox-logo.png
echo "Adding logo to Firefox entry in gamelist.xml..."
# Skip the entry on an update, so it isn't listed twice
[ -f /userdata/roms/ports/gamelist.xml ] || printf '<?xml version="1.0"?>\n<gameList/>\n' > /userdata/roms/ports/gamelist.xml
if ! grep -qF "./Firefox.sh<" /userdata/roms/ports/gamelist.xml; then
    xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
      -s "/gameList/game[last()]" -t elem -n "path" -v "./Firefox.sh" \
      -s "/gameList/game[last()]" -t elem -n "name" -v "Firefox" \
      -s "/gameList/game[last()]" -t elem -n "image" -v "./images/firefox-logo.png" \
      /userdata/roms/ports/gamelist.xml > /userdata/roms/ports/gamelist.xml.tmp && mv /userdata/roms/ports/gamelist.xml.tmp /userdata/roms/ports/gamelist.xml
fi
curl http://127.0.0.1:1234/reloadgames

echo
echo "Installation complete! You can now launch Firefox from the Ports menu."
