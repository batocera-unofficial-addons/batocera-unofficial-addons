#!/bin/bash
# BUA Installer: Flatpak for Batocera arm64
#
# Batocera x86_64 ships Flatpak; arm64 does not. This add-on installs a
# self-contained Flatpak bundle (flatpak, bwrap, xdg-dbus-proxy, gpg and all
# their libraries, glibc included) and the pieces Batocera x86 has built in:
#   - flatpak on PATH (/usr/bin/flatpak, restored at boot)
#   - the Flathub remote
#   - the "Applications" (flatpak) system in EmulationStation
#   - batocera-flatpak-update, which adds installed apps to that system
#   - the Flatpak Store (bauh, as on Batocera x86) in F1 > Applications
# Apps and runtimes go to /userdata/saves/flatpak, as on Batocera x86, so
# they survive Batocera updates.

APPNAME="Flatpak"
BUNDLE_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/flatpak-aarch64.tar.gz"
STORE_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/bauh-aarch64.tar.gz"

ADDONS_DIR="/userdata/system/add-ons"
APP_DIR="${ADDONS_DIR}/flatpak"
NEW_DIR="${ADDONS_DIR}/flatpak.new"
OLD_DIR="${ADDONS_DIR}/flatpak.old"
CONFIG_DIR="/userdata/system/configs/flatpak"
RESTORE_SCRIPT="${CONFIG_DIR}/restore_links.sh"
CUSTOM_SCRIPT="/userdata/system/custom.sh"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
ES_SYSTEM_CFG="${ES_CONFIG_DIR}/es_systems_flatpak.cfg"
ROMS_DIR="/userdata/roms/flatpak"
FLATPAK_DATA="/userdata/saves/flatpak"
TMP_TAR="/userdata/system/add-ons/flatpak-aarch64.tar.gz"
TMP_STORE_TAR="/userdata/system/add-ons/bauh-aarch64.tar.gz"
STORE_DIR="${APP_DIR}/store"
DESKTOP_DIR="/usr/share/applications"
STORE_DESKTOP="${CONFIG_DIR}/flatpak-store.desktop"
MIN_FREE_KB=$((2 * 1024 * 1024))

fail() {
    echo "ERROR: $1"
    dialog --title "$APPNAME" --msgbox "$1" 10 60 2>/dev/null
    rm -f "$TMP_TAR"
    rm -rf "$NEW_DIR"
    exit 1
}

# Step 1: Checks
arch=$(uname -m)
if [ "$arch" != "aarch64" ]; then
    fail "This Flatpak add-on is for Batocera arm64 only.\n\nBatocera $arch already includes Flatpak."
fi

free_kb=$(df -Pk /userdata | awk 'NR==2 {print $4}')
if [ -n "$free_kb" ] && [ "$free_kb" -lt "$MIN_FREE_KB" ]; then
    fail "Flatpak needs at least 2 GB of free space on /userdata (apps also need a runtime of several hundred MB)."
fi

# Step 2: Download and unpack the bundle
echo "Downloading Flatpak bundle..."
mkdir -p "$ADDONS_DIR"
rm -f "$TMP_TAR"
if ! wget -q --show-progress -O "$TMP_TAR" "$BUNDLE_URL" || [ ! -s "$TMP_TAR" ]; then
    fail "Failed to download the Flatpak bundle."
fi

echo "Unpacking..."
rm -rf "$NEW_DIR"
mkdir -p "$NEW_DIR"
if ! tar -xzf "$TMP_TAR" -C "$NEW_DIR" --strip-components=1; then
    fail "Failed to unpack the Flatpak bundle."
fi
rm -f "$TMP_TAR"

if ! "$NEW_DIR/bin/flatpak" --version; then
    fail "The bundled flatpak does not run on this system.\n\nPlease report this on the BUA Discord with your device and Batocera version."
fi

# Swap in the new bundle (a reinstall or update replaces only the bundle;
# apps and runtimes in /userdata/saves/flatpak are untouched)
rm -rf "$OLD_DIR"
if [ -d "$APP_DIR" ]; then
    mv "$APP_DIR" "$OLD_DIR"
fi
mv "$NEW_DIR" "$APP_DIR"
rm -rf "$OLD_DIR"
echo "Installed $(cat "$APP_DIR/VERSION" 2>/dev/null) to $APP_DIR"

# Step 2b: Flatpak Store (bauh). Optional: Flatpak works without it.
STORE_OK=0
echo "Downloading Flatpak Store..."
rm -f "$TMP_STORE_TAR"
mkdir -p "$CONFIG_DIR"
if wget -q --show-progress -O "$TMP_STORE_TAR" "$STORE_URL" && [ -s "$TMP_STORE_TAR" ] \
    && mkdir -p "$STORE_DIR" && tar -xzf "$TMP_STORE_TAR" -C "$STORE_DIR" --strip-components=1; then
    STORE_OK=1
    cat << EOF > "$STORE_DESKTOP"
[Desktop Entry]
Version=1.0
Type=Application
Name=Flatpak Store
Comment=Install and remove Flathub apps
Exec=${STORE_DIR}/bin/flatpak-store
Icon=applications-utilities
Terminal=false
Categories=batocera.linux;
EOF
    chmod +x "$STORE_DESKTOP"
    echo "Flatpak Store installed."
else
    echo "Warning: the Flatpak Store could not be installed; Flatpak itself works without it."
    rm -rf "$STORE_DIR"
    rm -f "$STORE_DESKTOP"
fi
rm -f "$TMP_STORE_TAR"

# Step 3: Put flatpak and batocera-flatpak-update on PATH, now and at boot.
# An existing real binary (not one of our links) is never replaced.
echo "Linking flatpak into /usr/bin..."
mkdir -p "$CONFIG_DIR"
cat << EOF > "$RESTORE_SCRIPT"
#!/bin/bash
# Created by the BUA Flatpak add-on: links the bundled tools into /usr/bin
for tool in flatpak batocera-flatpak-update; do
    target="${APP_DIR}/bin/\$tool"
    link="/usr/bin/\$tool"
    [ -x "\$target" ] || continue
    if [ ! -e "\$link" ] || [ "\$(readlink "\$link")" = "\$target" ]; then
        ln -sf "\$target" "\$link"
    fi
done
mkdir -p "${FLATPAK_DATA}/binaries"
# Flatpak Store entry in F1 > Applications
if [ -f "${STORE_DESKTOP}" ] && [ -x "${STORE_DIR}/bin/flatpak-store" ]; then
    cp -f "${STORE_DESKTOP}" "${DESKTOP_DIR}/flatpak-store.desktop"
    chmod +x "${DESKTOP_DIR}/flatpak-store.desktop"
fi
EOF
chmod +x "$RESTORE_SCRIPT"
bash "$RESTORE_SCRIPT"

[ -f "$CUSTOM_SCRIPT" ] || echo "#!/bin/bash" > "$CUSTOM_SCRIPT"
if ! grep -qF "$RESTORE_SCRIPT" "$CUSTOM_SCRIPT"; then
    echo "bash \"$RESTORE_SCRIPT\" &" >> "$CUSTOM_SCRIPT"
fi
chmod +x "$CUSTOM_SCRIPT"

if [ "$(readlink /usr/bin/flatpak)" != "$APP_DIR/bin/flatpak" ]; then
    echo "Note: /usr/bin/flatpak already exists and was left alone; BUA scripts use $APP_DIR/bin/flatpak directly."
fi

# Step 4: Flathub
echo "Adding Flathub repository..."
if ! "$APP_DIR/bin/flatpak" remote-add --system --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo; then
    fail "Flatpak was installed, but adding the Flathub repository failed.\n\nCheck the network connection and run the installer again."
fi

# Step 5: EmulationStation "Applications" system (same name, folder and
# extension as on Batocera x86, so its theme and gamelists work as is)
echo "Creating EmulationStation system..."
mkdir -p "$ES_CONFIG_DIR" "$ROMS_DIR/images"
cat << EOF > "$ES_SYSTEM_CFG"
<?xml version="1.0"?>
<systemList>
  <system>
    <fullname>Applications</fullname>
    <name>flatpak</name>
    <manufacturer>None</manufacturer>
    <release>None</release>
    <hardware>None</hardware>
    <path>${ROMS_DIR}</path>
    <extension>.flatpak</extension>
    <command>${APP_DIR}/bin/flatpak-launch %ROM%</command>
    <platform>pc</platform>
    <theme>flatpak</theme>
    <group>ports</group>
  </system>
</systemList>
EOF

# Step 6: Entries for apps that are already installed (reinstall)
"$APP_DIR/bin/batocera-flatpak-update"

if [ "$STORE_OK" = "1" ]; then
    STORE_MSG="Install apps with the Flatpak Store in F1 > Applications, or from a terminal"
else
    STORE_MSG="Install apps from a terminal"
fi

dialog --title "$APPNAME Installed" --msgbox \
"Flatpak $(cat "$APP_DIR/VERSION" 2>/dev/null) has been installed with the Flathub repository.\n\n${STORE_MSG} (F1 > Applications > Xterm or SSH), for example:\n  flatpak install flathub org.tuxfamily.XMoto\nthen run:\n  batocera-flatpak-update\n\nInstalled apps show in the Applications system.\n\nOnly apps with an arm64 (aarch64) build on Flathub can be installed." \
18 70 2>/dev/null

# New system: EmulationStation must restart to show it
killall -9 emulationstation
