#!/bin/bash

# Variables to update for different apps
APPNAME="OpenRGB"
AMD_SUFFIX="OpenRGB_0.9_x86_64_b5f46e3.AppImage"
ARM_SUFFIX="_arm64_"
ARM_API_URL="https://codeberg.org/api/v1/repos/OpenRGB/OpenRGB/releases/latest"
ARM_FALLBACK_URL="https://codeberg.org/OpenRGB/OpenRGB/releases/download/release_1.1/OpenRGB_1.1_arm64_8e16de2.AppImage"
LOGO_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/openrgb/extra/openrgb-logo.png"
# openrgb.org no longer hosts 0.9 (404); the same file is on Codeberg
REPO_BASE_URL="https://codeberg.org/OpenRGB/OpenRGB/releases/download/release_0.9/"

# Directories
ADDONS_DIR="/userdata/system/add-ons"
CONFIGS_DIR="/userdata/system/configs"
DESKTOP_DIR="/usr/share/applications"
CUSTOM_SCRIPT="/userdata/system/custom.sh"
APP_CONFIG_DIR="${CONFIGS_DIR}/${APPNAME,,}"
PERSISTENT_DESKTOP="${APP_CONFIG_DIR}/${APPNAME,,}.desktop"
DESKTOP_FILE="${DESKTOP_DIR}/${APPNAME,,}.desktop"

# Ensure directories exist
echo "Creating necessary directories..."
mkdir -p "$APP_CONFIG_DIR" "$ADDONS_DIR/${APPNAME,,}"
mkdir -p $ADDONS_DIR/${APPNAME,,}/extra

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    appimage_url="${REPO_BASE_URL}${AMD_SUFFIX}"
elif [ "$arch" == "aarch64" ]; then
    echo "Architecture: arm64 detected."
    if [ -n "$ARM_SUFFIX" ]; then
        # The arm64 AppImage is only published on Codeberg (from 1.0 on)
        appimage_url=$(curl -s "$ARM_API_URL" | jq -r --arg suffix "$ARM_SUFFIX" '
            .assets[]? | select((.name | contains($suffix)) and (.name | endswith(".AppImage"))) | .browser_download_url' 2>/dev/null | head -n 1)
        if [ -z "$appimage_url" ] || [ "$appimage_url" == "null" ]; then
            echo "Codeberg API lookup failed, using fallback URL."
            appimage_url="$ARM_FALLBACK_URL"
        fi
    else
        dialog --title "$APPNAME" --msgbox "No ARM64 AppImage suffix provided. Skipping download. Exiting." 8 60
        exit 1
    fi
else
    dialog --title "$APPNAME" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

if [ -z "$appimage_url" ]; then
    dialog --title "$APPNAME" --msgbox "No suitable AppImage found for architecture: $arch. Exiting." 8 60
    exit 1
fi

# Step 2: Download the AppImage
echo "Downloading $APPNAME AppImage from $appimage_url..."
mkdir -p "$ADDONS_DIR/${APPNAME,,}"
wget -q --show-progress -O "$ADDONS_DIR/${APPNAME,,}/${APPNAME,,}.AppImage.new" "$appimage_url" && mv -f "$ADDONS_DIR/${APPNAME,,}/${APPNAME,,}.AppImage.new" "$ADDONS_DIR/${APPNAME,,}/${APPNAME,,}.AppImage"

if [ $? -ne 0 ]; then
    rm -f "$ADDONS_DIR/${APPNAME,,}/${APPNAME,,}.AppImage.new"
    dialog --title "$APPNAME" --msgbox "Failed to download $APPNAME AppImage." 8 60
    exit 1
fi

chmod a+x "$ADDONS_DIR/${APPNAME,,}/${APPNAME,,}.AppImage"
echo "$APPNAME AppImage downloaded and marked as executable."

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
Name=$APPNAME
Exec=$ADDONS_DIR/${APPNAME,,}/${APPNAME,,}.AppImage
Icon=$ADDONS_DIR/${APPNAME,,}/extra/icon.png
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

echo "$APPNAME desktop entry creation complete."
