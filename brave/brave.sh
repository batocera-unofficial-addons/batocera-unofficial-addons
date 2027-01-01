#!/bin/bash

# Variables to update for different apps
APP_NAME="Brave"
REPO="srevinsaju/Brave-AppImage"
AMD_SUFFIX="x86_64.AppImage"
ARM_SUFFIX="-linux-arm64.zip"
ARM_REPO="brave/brave-browser"
ARM_FALLBACK_URL="https://github.com/brave/brave-browser/releases/download/v1.100.59/brave-browser-1.100.59-linux-arm64.zip"
LOGO_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/brave/extra/brave-logo.png"

# -----------------------------------------------------------------------------------------------------------------

ADDONS_DIR="/userdata/system/add-ons"
PORTS_DIR="/userdata/roms/ports"
LOGS_DIR="/userdata/system/logs"
GAME_LIST="/userdata/roms/ports/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/${APP_NAME}.sh"
LOGO_PATH="${PORTS_DIR}/images/${APP_NAME,,}-logo.png"

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    # Fetch all releases and find the first matching asset for the architecture
    releases_json=$(curl -s "https://api.github.com/repos/$REPO/releases")
    appimage_url=$(echo "$releases_json" | jq -r --arg suffix "$AMD_SUFFIX" '
        .[] | .assets[]? | select(.name | endswith($suffix)) | .browser_download_url' | head -n 1)
elif [ "$arch" == "aarch64" ]; then
    echo "Architecture: arm64 detected."
    if [ -n "$ARM_SUFFIX" ]; then
        # There is no ARM64 AppImage; use Brave's official portable zip instead.
        # The regex only matches stable builds (brave-browser-<ver>-linux-arm64.zip);
        # nightly/beta assets are named brave-browser-nightly-... / -beta-...
        asset_regex='^brave-browser-[0-9.]+-linux-arm64\.zip$'
        archive_url=$(curl -s "https://api.github.com/repos/$ARM_REPO/releases/latest" | jq -r --arg re "$asset_regex" '
            .assets[]? | select(.name | test($re)) | .browser_download_url' 2>/dev/null | head -n 1)
        if [ -z "$archive_url" ] || [ "$archive_url" == "null" ]; then
            archive_url=$(curl -s "https://api.github.com/repos/$ARM_REPO/releases?per_page=50" | jq -r --arg re "$asset_regex" '
                .[] | select(.prerelease == false and .draft == false) | .assets[]? | select(.name | test($re)) | .browser_download_url' 2>/dev/null | head -n 1)
        fi
        if [ -z "$archive_url" ] || [ "$archive_url" == "null" ]; then
            echo "GitHub API lookup failed, using fallback URL."
            archive_url="$ARM_FALLBACK_URL"
        fi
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
    wget -q --show-progress -O "$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage.new" "$appimage_url" && mv -f "$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage.new" "$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage"

    if [ $? -ne 0 ]; then
        rm -f "$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage.new"
        dialog --title "$APP_NAME" --msgbox "Failed to download $APP_NAME AppImage." 8 60
        exit 1
    fi

    chmod a+x "$ADDONS_DIR/${APP_NAME,,}/${APP_NAME,,}.AppImage"
    echo "$APP_NAME AppImage downloaded and marked as executable."
else
    # Step 2: Download and extract the portable build
    echo "Downloading $APP_NAME portable build from $archive_url..."
    mkdir -p "$ADDONS_DIR/${APP_NAME,,}"
    archive_file="$ADDONS_DIR/${APP_NAME,,}/brave-linux-arm64.zip"
    wget -q --show-progress -O "$archive_file" "$archive_url"

    if [ $? -ne 0 ]; then
        dialog --title "$APP_NAME" --msgbox "Failed to download $APP_NAME portable build." 8 60
        exit 1
    fi

    # Replace any previous version. The browser profile is kept: the launcher
    # sets HOME to the add-on folder, so it lives outside brave_portable.
    rm -rf "${ADDONS_DIR:?}/${APP_NAME,,}/brave_portable"
    mkdir -p "$ADDONS_DIR/${APP_NAME,,}/brave_portable"
    if ! unzip -oq "$archive_file" -d "$ADDONS_DIR/${APP_NAME,,}/brave_portable"; then
        dialog --title "$APP_NAME" --msgbox "Failed to extract $APP_NAME portable build." 8 60
        exit 1
    fi
    rm -f "$archive_file"

    if [ ! -f "$ADDONS_DIR/${APP_NAME,,}/brave_portable/brave" ]; then
        dialog --title "$APP_NAME" --msgbox "$APP_NAME binary not found after extraction. Exiting." 8 60
        exit 1
    fi
    chmod a+x "$ADDONS_DIR/${APP_NAME,,}/brave_portable/brave"
    echo "$APP_NAME portable build extracted to $ADDONS_DIR/${APP_NAME,,}/brave_portable."
fi

# Create persistent log directory
mkdir -p "$LOGS_DIR"

# Step 3: Create the app launch script
echo "Creating $APP_NAME script in Ports..."
mkdir -p "$PORTS_DIR"
if [ "$arch" == "x86_64" ]; then
cat << EOF > "$PORT_SCRIPT"
#!/bin/bash

# Environment setup
export \$(cat /proc/1/environ | tr '\0' '\n')
export DISPLAY=:0.0
export HOME=/userdata/system/add-ons/brave

# Directories and file paths
app_dir="$ADDONS_DIR/${APP_NAME,,}"
app_image="\${app_dir}/${APP_NAME,,}.AppImage"
log_dir="$LOGS_DIR"
log_file="\${log_dir}/${APP_NAME,,}.log"

# Ensure log directory exists
mkdir -p "\${log_dir}"

# Append all output to the log file
exec &> >(tee -a "\$log_file")
echo "\$(date): Launching $APP_NAME"

# Launch AppImage
if [ -x "\${app_image}" ]; then
    cd "\${app_dir}"
    ./${APP_NAME,,}.AppImage --no-sandbox > "\${log_file}" 2>&1
    echo "$APP_NAME exited."
else
    echo "$APP_NAME.AppImage not found or not executable."
    exit 1
fi
EOF
else
cat << EOF > "$PORT_SCRIPT"
#!/bin/bash

# Environment setup
export \$(cat /proc/1/environ | tr '\0' '\n')
export DISPLAY=:0.0
export HOME=/userdata/system/add-ons/brave

# Directories and file paths
app_dir="$ADDONS_DIR/${APP_NAME,,}/brave_portable"
app_bin="\${app_dir}/brave"
log_dir="$LOGS_DIR"
log_file="\${log_dir}/${APP_NAME,,}.log"

# Ensure log directory exists
mkdir -p "\${log_dir}"

# Append all output to the log file
exec &> >(tee -a "\$log_file")
echo "\$(date): Launching $APP_NAME"

# Launch the portable build
if [ -x "\${app_bin}" ]; then
    cd "\${app_dir}"
    ./brave --no-sandbox > "\${log_file}" 2>&1
    echo "$APP_NAME exited."
else
    echo "$APP_NAME binary not found or not executable."
    exit 1
fi
EOF
fi

chmod +x "$PORT_SCRIPT"

# Step 4: Refresh the Ports menu
echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

# Download the logo
echo "Downloading $APP_NAME logo..."
curl -L -o "$LOGO_PATH" "$LOGO_URL"
echo "Adding logo to $APP_NAME entry in gamelist.xml..."
xmlstarlet ed -d "/gameList/game[path='./${APP_NAME}.sh']" -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./${APP_NAME}.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "$APP_NAME" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/${APP_NAME,,}-logo.png" \
  "$GAME_LIST" > "$GAME_LIST.tmp" && mv "$GAME_LIST.tmp" "$GAME_LIST"
curl http://127.0.0.1:1234/reloadgames

echo
echo "Installation complete! You can now launch $APP_NAME from the Ports menu."
