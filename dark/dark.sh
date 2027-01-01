#!/bin/bash

echo "Preparing dark mode install..."

# Define paths
DEST_DIR="/userdata/system/add-ons/darkmode"
SERVICE_DIR="/userdata/system/services"
ZIP_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/dark/extra/Adwaita-dark.zip"
SERVICE_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/dark/extra/dark_mode"
ZIP_FILE="${DEST_DIR}/Adwaita-dark.zip"
SERVICE_FILE="${SERVICE_DIR}/dark_mode"

# Create destination folders
mkdir -p "$DEST_DIR" "$SERVICE_DIR"

# Download and extract theme
echo "Downloading Adwaita-dark.zip..."
if ! wget -q -O "$ZIP_FILE" "$ZIP_URL"; then
    rm -f "${ZIP_FILE:?}"
    dialog --title "Dark Theme" --msgbox "Error: Failed to download Adwaita-dark.zip" 8 60
    exit 1
fi
echo "Extracting theme..."
if ! unzip -oq "$ZIP_FILE" -d "$DEST_DIR"; then
    rm -f "${ZIP_FILE:?}"
    dialog --title "Dark Theme" --msgbox "Error: Failed to unpack Adwaita-dark.zip" 8 60
    exit 1
fi
rm -f "${ZIP_FILE:?}"

# Download service script
echo "Downloading dark_mode service..."
if ! wget -q -O "$SERVICE_FILE.new" "$SERVICE_URL"; then
    rm -f "${SERVICE_FILE:?}.new"
    dialog --title "Dark Theme" --msgbox "Error: Failed to download the dark_mode service" 8 60
    exit 1
fi
mv -f "$SERVICE_FILE.new" "$SERVICE_FILE"
chmod +x "$SERVICE_FILE"

echo "Dark mode install complete. You can toggle dark mode on and off via the services menu."
