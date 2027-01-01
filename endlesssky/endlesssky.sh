#!/bin/bash

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

LATEST=$(curl -s https://api.github.com/repos/endless-sky/endless-sky/releases/latest | grep '"tag_name"' | cut -d'"' -f4)
if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    appimage_url="https://github.com/endless-sky/endless-sky/releases/download/${LATEST}/Endless_Sky-${LATEST}-x86_64.AppImage"
else
    dialog --title "Endless Sky" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

# Step 2: Download the AppImage
echo "Downloading Endless Sky AppImage from $appimage_url..."
mkdir -p /userdata/system/add-ons/endless-sky
wget -q --show-progress -O /userdata/system/add-ons/endless-sky/EndlessSky.AppImage "$appimage_url"

if [ $? -ne 0 ]; then
    dialog --title "Endless Sky" --msgbox "Failed to download Endless Sky AppImage." 8 60
    exit 1
fi

chmod a+x /userdata/system/add-ons/endless-sky/EndlessSky.AppImage
echo "Endless Sky AppImage downloaded and marked as executable."

# Create persistent configuration and log directories
mkdir -p /userdata/system/add-ons/endless-sky/endless-sky-config
mkdir -p /userdata/system/logs

# Step 3: Create the Endless Sky Script
echo "Creating Endless Sky script in Ports..."
mkdir -p /userdata/roms/ports
# Older launchers kept saves and settings in /: copy what is still there
for old in /.local/share/endless-sky; do
    if [ -e "$old" ] && [ ! -L "$old" ] && [ ! -e "/userdata/system$old" ]; then
        mkdir -p "/userdata/system${old%/*}" && cp -a "$old" "/userdata/system$old"
    fi
done

cat << 'EOF' > /userdata/roms/ports/EndlessSky.sh
#!/bin/bash

# Environment setup
export $(cat /proc/1/environ | tr '\0' '\n')
# init's HOME is /, on Batocera's small RAM disk (lost at reboot): saves and
# settings belong in /userdata, like ES's own HOME
export HOME=/userdata/system
export DISPLAY=:0.0

# Directories and file paths
app_dir="/userdata/system/add-ons/endless-sky"
config_dir="${app_dir}/endless-sky-config"
config_symlink="${HOME}/.config/endless-sky"
app_image="${app_dir}/EndlessSky.AppImage"
log_dir="/userdata/system/logs"
log_file="${log_dir}/endless-sky.log"

# Ensure log directory exists
mkdir -p "${log_dir}"

# Append all output to the log file
exec &> >(tee -a "$log_file")
echo "$(date): Launching Endless Sky"

# Create persistent directory for Endless Sky config
mkdir -p "${config_dir}"

# Move existing config if present
if [ -d "${config_symlink}" ] && [ ! -L "${config_symlink}" ]; then
    mv "${config_symlink}" "${config_dir}"
fi

# Ensure config directory is symlinked
if [ ! -L "${config_symlink}" ]; then
    ln -sf "${config_dir}" "${config_symlink}"
fi

# Launch Endless Sky AppImage
if [ -x "${app_image}" ]; then
    cd "${app_dir}"
    ./EndlessSky.AppImage > "${log_file}" 2>&1
    echo "Endless Sky exited."
else
    echo "EndlessSky.AppImage not found or not executable."
    exit 1
fi
EOF

chmod +x /userdata/roms/ports/EndlessSky.sh

# Step 4: Refresh the Ports menu
echo "Refreshing Ports menu..."
curl http://127.0.0.1:1234/reloadgames

# Download the image
echo "Downloading Endless Sky logo..."
curl -L -o /userdata/roms/ports/images/endlessskylogo.png https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/endlesssky/extra/endlessskylogo.png

echo "Adding logo to Arcade Manager entry in gamelist.xml..."
xmlstarlet ed -d "/gameList/game[path='./EndlessSky.sh']" -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./EndlessSky.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "Endless Sky" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/endlessskylogo.png" \
  /userdata/roms/ports/gamelist.xml > /userdata/roms/ports/gamelist.xml.tmp && mv /userdata/roms/ports/gamelist.xml.tmp /userdata/roms/ports/gamelist.xml


curl http://127.0.0.1:1234/reloadgames

echo
echo "Installation complete! You can now launch Endless Sky from the Ports menu."

