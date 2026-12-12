#!/bin/bash

# PeaZip's own portable build (GTK2), from its GitHub releases, for both
# x86_64 and aarch64: the version the BUA Updater checks is the version
# installed.
APP_NAME="PeaZip"
REPO="peazip/PeaZip"
FALLBACK_TAG="11.5.0"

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
case "$(uname -m)" in
    x86_64)  ARCH_SUFFIX="LINUX.GTK2.x86_64.tar.gz" ;;
    aarch64) ARCH_SUFFIX="LINUX.GTK2.aarch64.tar.gz" ;;
    *)
        dialog --title "$APP_NAME" --msgbox "Unsupported architecture: $(uname -m). Exiting." 8 60
        exit 1
        ;;
esac

gtk2_found=""
for gtk2_lib in /usr/lib/libgtk-x11-2.0.so.0 /lib/libgtk-x11-2.0.so.0 /usr/lib64/libgtk-x11-2.0.so.0; do
    [ -e "$gtk2_lib" ] && gtk2_found="$gtk2_lib"
done
if [ -z "$gtk2_found" ]; then
    dialog --title "$APP_NAME" --msgbox "PeaZip needs the GTK2 library (libgtk-x11-2.0), which this Batocera build does not include. Exiting." 8 60
    exit 1
fi

# The latest release's tag, from where GitHub's "latest" page redirects to
tag=$(curl -sIL -o /dev/null -w '%{url_effective}' "https://github.com/${REPO}/releases/latest" | sed -n 's#.*/releases/tag/##p')
case "$tag" in
    ""|*[!0-9A-Za-z._-]*) echo "Could not read PeaZip's latest release, using $FALLBACK_TAG."; tag="$FALLBACK_TAG" ;;
esac
archive_url="https://github.com/${REPO}/releases/download/${tag}/peazip_portable-${tag}.${ARCH_SUFFIX}"
APP_EXEC="$ADDONS_DIR/${APP_NAME,,}/peazip_portable/peazip"

# Step 2: Download and extract the portable build
echo "Downloading $APP_NAME $tag from $archive_url..."
archive_file="$ADDONS_DIR/${APP_NAME,,}/extra/peazip_portable.tar.gz"
if ! wget -q --show-progress -O "$archive_file" "$archive_url"; then
    dialog --title "$APP_NAME" --msgbox "Failed to download $APP_NAME portable build." 8 60
    exit 1
fi

# Replace any previous version (and the AppImage BUA used to install) so
# stale files are not left behind
rm -rf "${ADDONS_DIR:?}/${APP_NAME,,}/peazip_portable"
rm -f "${ADDONS_DIR:?}/${APP_NAME,,}/${APP_NAME,,}.AppImage"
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
echo "$APP_NAME $tag extracted to $ADDONS_DIR/${APP_NAME,,}/peazip_portable."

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
