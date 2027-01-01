#!/usr/bin/env bash

# qBittorrent Installer for Batocera

# App Info
APPNAME="qBittorrent"
LATEST=$(curl -s https://api.github.com/repos/c0re100/qBittorrent-Enhanced-Edition/releases/latest | grep '"tag_name"' | cut -d'"' -f4)
APPHOME="c0re100/qBittorrent-Enhanced-Edition"
APPPATH="/userdata/system/add-ons/qbittorrent/qbittorrent.AppImage"
ICON="https://e7.pngegg.com/pngimages/380/378/png-clipart-qbittorrent-comparison-of-bittorrent-clients-others-blue-trademark.png"
COMMAND="/userdata/system/add-ons/qbittorrent/qbittorrent.AppImage"

# Detect system architecture
arch=$(uname -m)
if [ "$arch" == "x86_64" ]; then
    APPFILE="qBittorrent-Enhanced-Edition-x86_64.AppImage"
elif [ "$arch" == "aarch64" ]; then
    APPFILE="qBittorrent-Enhanced-Edition-aarch64.AppImage"
else
    dialog --title "$APPNAME" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

# Fall back to a known release if the GitHub API lookup failed
[ -z "$LATEST" ] && LATEST="release-5.3.1.10"
APPLINK="https://github.com/c0re100/qBittorrent-Enhanced-Edition/releases/download/${LATEST}/${APPFILE}"

# Define paths
add_ons="/userdata/system/add-ons"
appdir="$add_ons/qbittorrent"
extradir="$appdir/extra"

# Prepare directories
mkdir -p "$extradir"

# Download and install the app
cd "$extradir"
echo "Downloading $APPNAME..."
if ! curl --progress-bar -fL -O "$APPLINK" || [ ! -s "$APPFILE" ]; then
    rm -f "${APPFILE:?}"
    dialog --title "$APPNAME" --msgbox "Failed to download $APPNAME AppImage." 8 60
    exit 1
fi
chmod +x "$APPFILE"
mv "$APPFILE" "$APPPATH"
curl --progress-bar -L -o "icon.png" "$ICON"

# Create Desktop Shortcut
shortcut="$extradir/qbittorrent.desktop"
echo "[Desktop Entry]" > "$shortcut"
echo "Version=1.0" >> "$shortcut"
echo "Icon=$extradir/icon.png" >> "$shortcut"
echo "Exec=$COMMAND" >> "$shortcut"
echo "Terminal=false" >> "$shortcut"
echo "Type=Application" >> "$shortcut"
echo "Categories=Network;batocera.linux;" >> "$shortcut"
echo "Name=qBittorrent" >> "$shortcut"
chmod +x "$shortcut"
cp "$shortcut" /usr/share/applications/

# Create persistent desktop script
persistent_script="$extradir/startup.sh"
echo "#!/bin/bash" > "$persistent_script"
echo "if [ ! -f /usr/share/applications/$(basename "$shortcut") ]; then" >> "$persistent_script"
echo "    cp $shortcut /usr/share/applications/" >> "$persistent_script"
echo "fi" >> "$persistent_script"
chmod +x "$persistent_script"

# Add persistent script to custom.sh
csh="/userdata/system/custom.sh"
if ! grep -q "$persistent_script" "$csh"; then
    echo "$persistent_script &" >> "$csh"
fi

# Finish
echo "$APPNAME installed successfully."
