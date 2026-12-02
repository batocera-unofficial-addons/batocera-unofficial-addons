#!/bin/bash

# Variables to update for different apps
APP_NAME="PeaZip"
AMD_SUFFIX="peazip.AppImage"
ARM_SUFFIX=".LINUX.GTK2.aarch64.tar.gz"
REPO_BASE_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/"
ARM_REPO="peazip/PeaZip"
ARM_FALLBACK_URL="https://github.com/peazip/PeaZip/releases/download/11.4.0/peazip_portable-11.4.0.LINUX.GTK2.aarch64.tar.gz"

# -----------------------------------------------------------------------------------------------------------------
# Directories
ADDONS_DIR="/userdata/system/add-ons"
CONFIGS_DIR="/userdata/system/configs"
DESKTOP_DIR="/usr/share/applications"
CUSTOM_SCRIPT="/userdata/system/custom.sh"
APP_CONFIG_DIR="${CONFIGS_DIR}/${APP_NAME,,}"
APPNAME="PeaZip"
DESKTOP_FILE="/usr/share/applications/${APPNAME}.desktop"
PERSISTENT_DESKTOP="/userdata/system/configs/${APPNAME,,}/${APPNAME}.desktop"
ICON_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/${APPNAME,,}/extra/peazip-icon.png"
# Ensure directories exist
echo "Creating necessary directories..."
mkdir -p "$APP_CONFIG_DIR" "$ADDONS_DIR/${APP_NAME,,}"
mkdir -p $ADDONS_DIR/${APP_NAME,,}/extra

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    appimage_url="${REPO_BASE_URL}${AMD_SUFFIX}"
    APP_EXEC="$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage"
elif [ "$arch" == "aarch64" ]; then
    echo "Architecture: arm64 detected."
    if [ -n "$ARM_SUFFIX" ]; then
        # The aarch64 build of PeaZip is a GTK2 portable tarball, not an AppImage
        gtk2_found=""
        for gtk2_lib in /usr/lib/libgtk-x11-2.0.so.0 /lib/libgtk-x11-2.0.so.0 /usr/lib64/libgtk-x11-2.0.so.0; do
            [ -e "$gtk2_lib" ] && gtk2_found="$gtk2_lib"
        done
        if [ -z "$gtk2_found" ]; then
            dialog --title "$APP_NAME" --msgbox "PeaZip for ARM64 needs the GTK2 library (libgtk-x11-2.0), which this Batocera build does not include. Exiting." 8 60
            exit 1
        fi
        archive_url=$(curl -s "https://api.github.com/repos/${ARM_REPO}/releases/latest" | jq -r --arg suffix "$ARM_SUFFIX" '
            .assets[]? | select((.name | startswith("peazip_portable-")) and (.name | endswith($suffix))) | .browser_download_url' 2>/dev/null | head -n 1)
        if [ -z "$archive_url" ] || [ "$archive_url" == "null" ]; then
            echo "GitHub API lookup failed, using fallback URL."
            archive_url="$ARM_FALLBACK_URL"
        fi
        APP_EXEC="$ADDONS_DIR/${APP_NAME,,}/peazip_portable/peazip"
    else
        dialog --title "$APP_NAME" --msgbox "No ARM64 AppImage suffix provided. Skipping download. Exiting." 8 60
        exit 1
    fi
else
    dialog --title "$APP_NAME" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

if [ "$arch" == "x86_64" ]; then
    if [ -z "$appimage_url" ]; then
        dialog --title "$APP_NAME" --msgbox "No suitable AppImage found for architecture: $arch. Exiting." 8 60
        exit 1
    fi

    # Step 2: Download the AppImage
    echo "Downloading $APP_NAME AppImage from $appimage_url..."
    mkdir -p "$ADDONS_DIR/${APP_NAME,,}"
    wget -q --show-progress -O "$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage" "$appimage_url"

    if [ $? -ne 0 ]; then
        dialog --title "$APP_NAME" --msgbox "Failed to download $APP_NAME AppImage." 8 60
        exit 1
    fi

    chmod a+x "$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage"
    echo "$APP_NAME AppImage downloaded and marked as executable."
else
    # Step 2: Download and extract the portable build
    echo "Downloading $APP_NAME portable build from $archive_url..."
    archive_file="$ADDONS_DIR/${APP_NAME,,}/extra/peazip_portable.tar.gz"
    wget -q --show-progress -O "$archive_file" "$archive_url"

    if [ $? -ne 0 ]; then
        dialog --title "$APP_NAME" --msgbox "Failed to download $APP_NAME portable build." 8 60
        exit 1
    fi

    # Replace any previous version so stale files are not left behind
    rm -rf "${ADDONS_DIR:?}/${APP_NAME,,}/peazip_portable"
    mkdir -p "$ADDONS_DIR/${APP_NAME,,}/peazip_portable"
    if ! tar -xzf "$archive_file" -C "$ADDONS_DIR/${APP_NAME,,}/peazip_portable" --strip-components=1; then
        dialog --title "$APP_NAME" --msgbox "Failed to extract $APP_NAME portable build." 8 60
        exit 1
    fi
    rm -f "$archive_file"

    if [ ! -x "$APP_EXEC" ]; then
        dialog --title "$APP_NAME" --msgbox "$APP_NAME binary not found after extraction. Exiting." 8 60
        exit 1
    fi
    echo "$APP_NAME portable build extracted to $ADDONS_DIR/${APP_NAME,,}/peazip_portable."
fi

# Step 2.5: Download the application icon
echo "Downloading $APP_NAME icon..."
wget -q --show-progress -O "$ADDONS_DIR/${APP_NAME,,}/extra/icon.png" "$ICON_URL"

if [ $? -ne 0 ]; then
    dialog --title "$APP_NAME" --msgbox "Failed to download $APP_NAME icon." 8 60
    exit 1
fi

# Update ICON_PATH to use the downloaded icon
ICON_PATH="$ADDONS_DIR/$APP_NAME/icon.png"

# Create persistent desktop entry
echo "Creating persistent desktop entry for ${APPNAME}..."
cat <<EOF > "$PERSISTENT_DESKTOP"
[Desktop Entry]
Version=1.0
Type=Application
Name=${APPNAME}
Exec=$APP_EXEC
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
