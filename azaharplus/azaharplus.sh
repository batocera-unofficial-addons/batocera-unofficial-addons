#!/bin/bash
# Installer for AzaharPlus, a 3DS emulator offered as an alternative to Azahar
# in the 3ds system's emulator list.
# Batocera 44 replaced configgen/emulatorlauncher with batocera-launch, which
# finds emulators through Python entry points, so the installer reads the
# Batocera version and installs the matching launcher.

# Variables
install_dir="/userdata/system/add-ons/azaharplus"
es_config_dir="/userdata/system/configs/emulationstation"
# Python's per-user site-packages, as seen by EmulationStation (HOME=/userdata/system)
user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())')
base_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/azaharplus"
bua_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/app"

fail() {
    dialog --title "AzaharPlus" --msgbox "$1" 8 60
    exit 1
}

# Download to a temporary file first, so a failed download keeps the installed one
fetch() {
    wget -q --show-progress -O "$1.tmp" "$2" && mv -f "$1.tmp" "$1" && return 0
    rm -f "$1.tmp"
    return 1
}

# Pick the launcher by Batocera version: 44 and later use batocera-launch,
# 43 and earlier use configgen's emulatorlauncher.
batocera_version=$(batocera-version 2>/dev/null)
major=$(echo "$batocera_version" | grep -o '^[0-9]*')
echo "Batocera version: ${batocera_version:-unknown}"
[ -n "$major" ] || fail "Could not read the Batocera version."
if [ "$major" -ge 44 ]; then
    launcher="batocera-launch"
    package="batocera_launch.emulators.azahar"
else
    launcher="emulatorlauncher"
    package="configgen.generators"
fi
# Make sure that launcher is really there (early Batocera 44 test builds still
# had configgen). -I keeps the per-user folders and the current directory out,
# so only the system's own packages count. On 44 the emulator builds on
# Batocera's own Azahar emulator, so check for that too.
python3 -I -c "import $package" 2>/dev/null \
    || fail "Batocera $major should have $launcher, but $package is missing. AzaharPlus was not installed."
echo "Launcher: $launcher"

# Ensure BUA Python hook is present (it lets emulatorlauncher find the generator)
if [ "$launcher" = "emulatorlauncher" ] && [ ! -f "$user_site/usercustomize.py" ]; then
    echo "Installing BUA Python hook..."
    mkdir -p "$user_site"
    wget -q --show-progress -O "$user_site/usercustomize.py" "$bua_url/usercustomize.py"
fi

# Prepare installation directory
echo "Setting up installation directory at $install_dir..."
mkdir -p "$install_dir" "$es_config_dir"

# Get latest AzaharPlus AppImage release URL
echo "Fetching latest AzaharPlus release..."
azaharplus_url=$(curl -fsSL https://api.github.com/repos/AzaharPlus/AzaharPlus/releases/latest \
    | grep '"browser_download_url"' \
    | grep -i '\.AppImage"' \
    | head -1 \
    | cut -d '"' -f 4)

if [ -z "$azaharplus_url" ]; then
    dialog --title "AzaharPlus" --msgbox "Failed to find an AzaharPlus AppImage in the latest release." 8 60
    exit 1
fi

# Download the AppImage and unpack it to $install_dir/app. Run from the
# AppImage, AzaharPlus took about 6 s to end after it closed (the AppImage
# unmounting itself), longer than Batocera waits when a game is stopped, so
# Batocera killed it every time. Unpacked, it ends as soon as it closes.
echo "Downloading AzaharPlus AppImage..."
work_dir=/tmp/azaharplus-install
rm -rf "$work_dir"
mkdir -p "$work_dir"
if ! wget -q --show-progress -O "$work_dir/azahar.AppImage" "$azaharplus_url"; then
    rm -rf "$work_dir"
    dialog --title "AzaharPlus" --msgbox "Failed to download AzaharPlus." 8 60
    exit 1
fi
chmod +x "$work_dir/azahar.AppImage"
echo "Unpacking AzaharPlus..."
(cd "$work_dir" && ./azahar.AppImage --appimage-extract >/dev/null 2>&1)
# Newer AppImages unpack to AppDir, older ones to squashfs-root
unpacked=""
for dir in AppDir squashfs-root; do
    if [ -x "$work_dir/$dir/AppRun" ]; then
        rm -rf "$install_dir/app-tmp"
        mv "$work_dir/$dir" "$install_dir/app-tmp" && unpacked=1
        break
    fi
done
rm -rf "$work_dir"
if [ -z "$unpacked" ]; then
    rm -rf "$install_dir/app-tmp"
    fail "Failed to unpack AzaharPlus."
fi
# Only now replace the installed program
rm -rf "$install_dir/app"
mv "$install_dir/app-tmp" "$install_dir/app" || fail "Failed to install AzaharPlus."

# Download the launcher for this Batocera
if [ "$launcher" = "batocera-launch" ]; then
    # A package plus the dist-info that registers it as the "azaharplus" emulator
    echo "Downloading batocera-launch emulator..."
    plugin_dir="$user_site/batocera_launch_azaharplus"
    dist_info="$user_site/batocera_launch_azaharplus-1.0.dist-info"
    mkdir -p "$plugin_dir" "$dist_info"
    fetch "$plugin_dir/__init__.py" "$base_url/launch/batocera_launch_azaharplus/__init__.py" \
        || fail "Failed to download the batocera-launch emulator."
    printf 'Metadata-Version: 2.1\nName: batocera-launch-azaharplus\nVersion: 1.0\n' > "$dist_info/METADATA"
    printf '[batocera_launch.emulators]\nazaharplus = batocera_launch_azaharplus:AzaharPlus\n' > "$dist_info/entry_points.txt"
    rm -rf "$install_dir/generator"
else
    echo "Downloading generator..."
    mkdir -p "$install_dir/generator/azaharplus"
    fetch "$install_dir/generator/azaharplus/__init__.py" "$base_url/generator/azaharplus/__init__.py" \
        || fail "Failed to download the generator."
    fetch "$install_dir/generator/azaharplus/azaharplusGenerator.py" "$base_url/generator/azaharplus/azaharplusGenerator.py" \
        || fail "Failed to download the generator."
fi
# Older installs ran this; older launchers don't look for app/
rm -f "$install_dir/azahar.AppImage"

# Download and deploy ES config files
echo "Downloading ES configs..."
fetch "$es_config_dir/es_systems_3ds.cfg" "$base_url/extra/es_systems_3ds.cfg" \
    || fail "Failed to download the ES configs."
fetch "$es_config_dir/es_features_azaharplus.cfg" "$base_url/extra/es_features_azaharplus.cfg" \
    || fail "Failed to download the ES configs."

# Controller-to-mouse mapping (right stick moves the touch-screen pointer, R3
# clicks). evmapy looks it up by emulator name, and Batocera only ships it as
# 3ds.azahar.keys, so give AzaharPlus its own copy. Keep a user-edited one.
evmapy_keys="/userdata/system/configs/evmapy/azaharplus.keys"
if [ -f /usr/share/evmapy/3ds.azahar.keys ] && [ ! -f "$evmapy_keys" ]; then
    echo "Adding controller mapping..."
    mkdir -p "$(dirname "$evmapy_keys")"
    cp /usr/share/evmapy/3ds.azahar.keys "$evmapy_keys"
fi

# Icon: the AppImage's .DirIcon (a PNG, possibly a link to one), else the
# SVG older releases had
echo "Adding icon..."
mkdir -p "$install_dir/extra"
icon="$install_dir/app/.DirIcon"
svg="$install_dir/app/usr/share/icons/hicolor/scalable/apps/org.azahar_emu.Azahar.svg"
if [ -f "$icon" ] && [ "$(head -c4 "$icon" | od -An -c | tr -d ' ')" = '211PNG' ]; then
    cp -fL "$icon" "$install_dir/extra/icon.png"
elif [ -f "$svg" ]; then
    rsvg-convert -w 256 -h 256 "$svg" -o "$install_dir/extra/icon.png"
fi

# Create persistent desktop entry
echo "Creating desktop entry..."
desktop_file="/usr/share/applications/AzaharPlus.desktop"
persistent_desktop="/userdata/system/configs/azaharplus/AzaharPlus.desktop"
mkdir -p /userdata/system/configs/azaharplus
cat <<DESKTOP > "$persistent_desktop"
[Desktop Entry]
Version=1.0
Type=Application
Name=AzaharPlus
Exec=$install_dir/app/AppRun
Icon=$install_dir/extra/icon.png
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
chmod +x "$persistent_desktop"
cp "$persistent_desktop" "$desktop_file"
chmod +x "$desktop_file"

# Restore desktop entry on boot
restore_script="/userdata/system/configs/azaharplus/restore_desktop_entry.sh"
cat <<RESTORE > "$restore_script"
#!/bin/bash
if [ ! -f "$desktop_file" ]; then
    cp "$persistent_desktop" "$desktop_file"
    chmod +x "$desktop_file"
fi
RESTORE
chmod +x "$restore_script"
if ! grep -q "$restore_script" /userdata/system/custom.sh; then
    echo "bash \"$restore_script\" &" >> /userdata/system/custom.sh
fi
chmod +x /userdata/system/custom.sh

# Finish
echo "AzaharPlus installation complete."
killall -9 emulationstation
