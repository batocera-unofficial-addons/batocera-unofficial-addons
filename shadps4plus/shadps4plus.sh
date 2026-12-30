#!/bin/bash

# Variables
install_dir="/userdata/system/add-ons/shadps4"

# URLs
shadps4_release_url="https://github.com/AzaharPlus/shadPS4Plus/releases/download/SHAD_PS4_PLUS_0_12_0_A/ShadPs4Plus-0.12.0-A-linux.zip"

# Prepare the installation directory
echo "Setting up installation directory at $install_dir..."
# Everything is downloaded here first, so a failed download leaves an installed
# ShadPS4 working
stage_dir="/userdata/system/add-ons/.shadps4-tmp"
fail() {
    rm -rf "$stage_dir"
    dialog --title "ShadPS4" --msgbox "$1" 8 60
    exit 1
}
rm -rf "$stage_dir"
mkdir -p "$stage_dir/extra"
mkdir -p /userdata/system/.local/share/shadPS4

# Download ShadPS4 v0.7.0 QT build
echo "Downloading ShadPS4 Plus build..."
wget -q --show-progress -O "$stage_dir/shadps4.zip" "$shadps4_release_url" || fail "Failed to download ShadPS4 Plus."

# Unzip files
echo "Unzipping downloaded files..."
unzip -q "$stage_dir/shadps4.zip" -d "$stage_dir/new" || fail "Failed to extract ShadPS4 Plus."
[ -s "$stage_dir/new/shadps4plus.AppImage" ] || fail "The ShadPS4 Plus download has no AppImage."

# Download supporting scripts
monitor_script_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/shadps4plus/monitor_shadps4.sh"
launchers_script_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/shadps4plus/create_game_launchers.sh"

wget -q --show-progress -O "$stage_dir/monitor_shadps4.sh" "$monitor_script_url" || fail "Failed to download monitor_shadps4.sh."
wget -q --show-progress -O "$stage_dir/create_game_launchers.sh" "$launchers_script_url" || fail "Failed to download create_game_launchers.sh."
icon_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/shadps4plus/extra/shadps4-icon.png"
wget -q --show-progress -O "$stage_dir/extra/shadps4-icon.png" "$icon_url" || fail "Failed to download the ShadPS4 icon."
chmod a+x "$stage_dir/new/shadps4plus.AppImage" "$stage_dir/monitor_shadps4.sh" "$stage_dir/create_game_launchers.sh"

# Replace the program files only. images/ stays: it holds the box art of the
# games already in the PS4 gamelist, which is not downloaded again.
mkdir -p "$install_dir/extra"
mv -f "$stage_dir/new/shadps4plus.AppImage" "$stage_dir/monitor_shadps4.sh" "$stage_dir/create_game_launchers.sh" "$install_dir/" \
    && mv -f "$stage_dir/extra/shadps4-icon.png" "$install_dir/extra/" || fail "Failed to install ShadPS4 Plus."
rm -rf "$stage_dir"

# Create launcher script
cat <<EOF > "$install_dir/launch_shadps4.sh"
#!/bin/bash
# Start monitor script
"$install_dir/monitor_shadps4.sh" &
# Launch the ShadPS4 QT AppImage
DISPLAY=:0.0 "$install_dir/shadps4plus.AppImage" "\$@"
EOF
chmod +x "$install_dir/launch_shadps4.sh"

# Setup desktop entry
cat <<EOF > "$install_dir/shadps4.desktop"
[Desktop Entry]
Version=1.0
Type=Application
Name=ShadPS4 Emulator
Exec=$install_dir/launch_shadps4.sh
Icon=$install_dir/extra/shadps4-icon.png
Terminal=false
Categories=Game;batocera.linux;
EOF

chmod +x "$install_dir/shadps4.desktop"
cp "$install_dir/shadps4.desktop" /usr/share/applications/shadps4.desktop

# Restore desktop entry script
cat <<EOF > "$install_dir/restore_desktop_entry.sh"
#!/bin/bash
desktop_file="/usr/share/applications/shadps4.desktop"
if [ ! -f "\$desktop_file" ]; then
    cp "$install_dir/shadps4.desktop" "\$desktop_file"
    chmod +x "\$desktop_file"
fi
EOF
chmod +x "$install_dir/restore_desktop_entry.sh"

# Add to startup script
custom_startup="/userdata/system/custom.sh"
if ! grep -q "$install_dir/restore_desktop_entry.sh" "$custom_startup"; then
    echo "bash $install_dir/restore_desktop_entry.sh &" >> "$custom_startup"
fi
chmod +x "$custom_startup"

# Run ES System Script
curl -L https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/shadps4plus/es_ps4/es_ps4_install.sh | bash

# Finish
killall -9 emulationstation
