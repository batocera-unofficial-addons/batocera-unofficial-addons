#!/bin/bash
# Installer for KDE Plasma Desktop: the full KDE Plasma 6 desktop on
# Batocera 44 and later (Wayland/labwc), opened with F1 in EmulationStation
# like the old desktop, and from Ports > KDE Plasma.
#
# Plasma comes from an Arch Linux system kept in its own folder
# (/userdata/system/add-ons/kdeplasma, about 4-5 GB) and runs with chroot, so
# Batocera's own files and libraries are not changed. KDE's compositor runs
# full screen inside Batocera's labwc; logging out returns to
# EmulationStation. Needs internet to install (about 750 MB to download), not
# to use. Running this again updates Plasma.

APPNAME="KDE Plasma"
install_dir="/userdata/system/add-ons/kdeplasma"
ports_dir="/userdata/roms/ports"
port_script="$ports_dir/KDE Plasma.sh"
service_file="/userdata/system/services/kdeplasma"
base_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/kdeplasma"
log_file="/userdata/system/logs/kdeplasma-install.log"

fail() {
    dialog --title "$APPNAME" --msgbox "$1" 10 60
    exit 1
}

# Checks: x86_64, running Wayland desktop (labwc)
[ "$(uname -m)" = "x86_64" ] || fail "KDE Plasma Desktop is for x86_64 machines. This one is $(uname -m)."
pgrep -x labwc >/dev/null || fail "KDE Plasma Desktop needs Batocera's Wayland desktop (labwc), which is not running.\n\nTry Native Desktop instead."
free_kb=$(df -Pk /userdata | awk 'NR==2 {print $4}')
if [ ! -d "$install_dir/rootfs/usr" ] && [ "${free_kb:-0}" -lt 8000000 ]; then
    fail "KDE Plasma Desktop needs about 8 GB of free space on /userdata to install."
fi

# Not while it is running
if pgrep -f '^/usr/bin/startplasma-waylan[d]' >/dev/null; then
    fail "KDE Plasma is running. Log out of Plasma first, then install again."
fi

echo "Installing $APPNAME..."
mkdir -p "$install_dir" /userdata/system/logs

# The add-on's own scripts
echo "Downloading $APPNAME scripts..."
for f in kdeplasma-build.sh kdeplasma-launch.sh kdeplasma-enter.py kdeplasma-exit.sh kdeplasma-places.py kdeplasma-apps.py kdeplasma-service kdeplasma-logo.png; do
    wget -q --show-progress -O "$install_dir/$f" "$base_url/extra/$f" || fail "Failed to download $f."
done
chmod +x "$install_dir"/*.sh "$install_dir/kdeplasma-service"

# Batocera's own tools in Plasma (kdeplasma_fileactions service, see
# fileactions/fileactions.py): Batocera's file-manager right-click actions in
# Dolphin, the network and Bluetooth in the system tray, and Batocera Settings
# (also in System Settings > Batocera)
fa_files="
    container/batocera-ask
    container/batocera-file-action
    container/batocera-network
    container/batocera-settings
    container/btplasmoid/main.qml
    container/btplasmoid/metadata.json
    container/create-symlink
    container/network-tray-setup
    container/pick-folder.qml
    container/plasmoid/main.qml
    container/plasmoid/metadata.json
    container/settings/AudioPage.qml
    container/settings/Backend.qml
    container/settings/BluetoothPage.qml
    container/settings/DisplayPage.qml
    container/settings/Main.qml
    container/settings/NetworkPage.qml
    container/settings/ServicesPage.qml
    container/settings/SystemPage.qml
    fa_match.py
    fileactions.py
    kdeplasma_fileactions
    netbridge.py
    settingsbridge.py
"
rm -rf "$install_dir/fileactions"
for f in $fa_files; do
    mkdir -p "$(dirname "$install_dir/fileactions/$f")"
    wget -q -O "$install_dir/fileactions/$f" "$base_url/extra/fileactions/$f" || fail "Failed to download fileactions/$f."
done
chmod +x "$install_dir/fileactions/fileactions.py" "$install_dir/fileactions/kdeplasma_fileactions"

# Build (or update) the Plasma container. This is the long part.
echo "Building the Plasma system. This takes a while, depending on your internet speed."
bash "$install_dir/kdeplasma-build.sh" 2>&1 | tee "$log_file"
[ "${PIPESTATUS[0]}" -eq 0 ] || fail "Installing Plasma failed. See $log_file"

# F1 opens Plasma: a Batocera service, enabled at boot. The last desktop
# installed gets F1, so the Native Wayland Desktop's service is stopped and
# switched off (the Native Wayland Desktop itself stays installed and opens from Ports).
echo "Setting up F1..."
# Older desktops (Light Desktop, Desktop for Batocera and its DRL services
# "desktop" and "desktop_drl") are X11-only or replaced, and their services
# take F1 at boot in ways Plasma's bind mount cannot override. They are removed
# with the same cleanup the Native Desktop uses; the Docker "Desktop" add-on
# is never touched.
cleanup_script=$(mktemp)
if curl -fsSL -o "$cleanup_script" "https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/native-desktop/native-desktop-legacy-cleanup.sh"; then
    bash "$cleanup_script" install
else
    echo "Could not download the cleanup for older desktops; skipped."
fi
rm -f "$cleanup_script"
# The Native X11 Desktop cannot run on Wayland, but /userdata survives a switch
# from the X11 image and its service would still take F1 at boot: switch it off
for svc in native_x11_desktop native-x11-desktop; do
  if [ -f "/userdata/system/services/$svc" ]; then
    bash "/userdata/system/services/$svc" stop >/dev/null 2>&1
    batocera-services disable "$svc" >/dev/null 2>&1
  fi
done
# (native-wayland-desktop is its service name from before hyphens were dropped)
for svc in native_wayland_desktop native-wayland-desktop; do
  if [ -f "/userdata/system/services/$svc" ]; then
    bash "/userdata/system/services/$svc" stop >/dev/null 2>&1
    batocera-services disable "$svc" >/dev/null 2>&1
    echo "F1 now opens KDE Plasma instead of the Native Wayland Desktop (the Native Wayland Desktop is still in Ports)."
  fi
done
mkdir -p /userdata/system/services
cp -f "$install_dir/kdeplasma-service" "$service_file"
chmod +x "$service_file"
batocera-services enable kdeplasma >/dev/null 2>&1
batocera-services start kdeplasma >/dev/null 2>&1 || bash "$service_file" start

# Batocera's tools in Plasma: their service, restarted so an update takes effect
echo "Setting up Batocera's tools in Plasma..."
fa_service="/userdata/system/services/kdeplasma_fileactions"
[ -f "$fa_service" ] && bash "$fa_service" stop >/dev/null 2>&1
cp -f "$install_dir/fileactions/kdeplasma_fileactions" "$fa_service"
chmod +x "$fa_service"
batocera-services enable kdeplasma_fileactions >/dev/null 2>&1
bash "$fa_service" start

# Ports entry, with a controller mapping (left stick is the mouse, A/B click,
# Hotkey+Start logs out)
echo "Creating Ports entry..."
mkdir -p "$ports_dir/images"
cat > "$port_script" <<'EOF'
#!/bin/bash
# KDE Plasma Desktop (BUA). F1 in EmulationStation opens it too.
# Log out of Plasma, or press Hotkey+Start, to return to EmulationStation.
exec /userdata/system/add-ons/kdeplasma/kdeplasma-launch.sh
EOF
chmod +x "$port_script"
wget -q --show-progress -O "$port_script.keys" "$base_url/extra/kdeplasma.keys" || fail "Failed to download the controller mapping."

# Logo in the Ports list
cp -f "$install_dir/kdeplasma-logo.png" "$ports_dir/images/kdeplasma-logo.png"
gamelist="$ports_dir/gamelist.xml"
[ -s "$gamelist" ] || printf '<?xml version="1.0"?>\n<gameList>\n</gameList>\n' > "$gamelist"
xmlstarlet ed -L -d "/gameList/game[path='./KDE Plasma.sh']" "$gamelist"
xmlstarlet ed -L \
    -s /gameList -t elem -n gameTMP \
    -s //gameTMP -t elem -n path -v "./KDE Plasma.sh" \
    -s //gameTMP -t elem -n name -v "KDE Plasma" \
    -s //gameTMP -t elem -n desc -v "The KDE Plasma desktop. F1 in EmulationStation opens it too. Log out, or press Hotkey+Start, to return." \
    -s //gameTMP -t elem -n image -v "./images/kdeplasma-logo.png" \
    -r //gameTMP -v game \
    "$gamelist"

# Refresh the Ports menu
curl -s http://127.0.0.1:1234/reloadgames >/dev/null

echo ""
echo "$APPNAME is installed."
echo "Press F1 in EmulationStation, or open Ports > KDE Plasma."
echo "Press EmulationStation in Plasma's taskbar, or log out, to return to EmulationStation."
