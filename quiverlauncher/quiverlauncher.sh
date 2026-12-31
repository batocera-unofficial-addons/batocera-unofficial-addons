#!/bin/bash

# Variables to update for different apps
APP_NAME="QuiverLauncher"
DISPLAY_NAME="Quiver Launcher"
REPO="QuiverLauncher/quiver-launcher"
# Asset name endings, space-separated (Batocera's jq has no regex support).
# Quiver 3.x named its AppImages QuiverLauncher-linux-x64.AppImage /
# -linux-arm64.AppImage; 4.x names them QuiverLauncher_<version>_amd64.AppImage
# and has no arm64 AppImage (yet).
AMD_PATTERN='linux-x64.AppImage _amd64.AppImage _x86_64.AppImage'
ARM_PATTERN='linux-arm64.AppImage _arm64.AppImage _aarch64.AppImage'
# Quiver's official icon and name logo, linked from its repo at a fixed commit
# (v4.4.1): its trademark terms don't allow copying them into this repo, and the
# icon moved once already
LOGO_URL="https://raw.githubusercontent.com/QuiverLauncher/quiver-launcher/142da11a5ec1d9e80cb287064ce71846a95ca183/apps/launcher/src-tauri/icons/icon.png"
WORDMARK_URL="https://raw.githubusercontent.com/QuiverLauncher/quiver-launcher/142da11a5ec1d9e80cb287064ce71846a95ca183/apps/launcher/src-tauri/steam-art/logo.png"
SCRIPTS_BASE_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/quiverlauncher/extra"

# -----------------------------------------------------------------------------------------------------------------

ADDONS_DIR="/userdata/system/add-ons"
LOGS_DIR="/userdata/system/logs"
APP_DIR="${ADDONS_DIR}/${APP_NAME,,}"
ROMS_DIR="/userdata/roms/quiver"
GAME_LIST="${ROMS_DIR}/gamelist.xml"
MAIN_SCRIPT="${ROMS_DIR}/${APP_NAME}.sh"
LOGO_PATH="${ROMS_DIR}/images/${APP_NAME,,}-logo.png"
WORDMARK_PATH="${ROMS_DIR}/images/${APP_NAME,,}-wordmark.png"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
BATOCERA_CONF="/userdata/system/batocera.conf"

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

# The newest stable release that has an AppImage for this architecture (not
# just /releases/latest: a release can drop an architecture, as 4.x did arm64)
find_appimage() {
    curl -sL "https://api.github.com/repos/$REPO/releases?per_page=30" | jq -r --arg ends "$1" '
        ($ends | split(" ")) as $e
        | first(.[] | select((.draft or .prerelease) | not)
              | .assets[] | select(.name as $n | any($e[]; . as $x | $n | endswith($x)))
              | .browser_download_url) // empty' 2>/dev/null
}

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    appimage_url=$(find_appimage "$AMD_PATTERN")
elif [ "$arch" == "aarch64" ]; then
    echo "Architecture: arm64 detected."
    appimage_url=$(find_appimage "$ARM_PATTERN")
else
    dialog --title "$DISPLAY_NAME" --msgbox "Unsupported architecture: $arch. Exiting." 8 60
    exit 1
fi

if [ -z "$appimage_url" ]; then
    dialog --title "$DISPLAY_NAME" --msgbox "No suitable AppImage found for architecture: $arch. Exiting." 8 60
    exit 1
fi

# Batocera 44 replaced emulatorlauncher with batocera-launch; the ES system
# has to call whichever one this Batocera has
batocera_version=$(batocera-version 2>/dev/null)
batocera_major=$(echo "$batocera_version" | grep -o '^[0-9]*')
echo "Batocera version: ${batocera_version:-unknown}"
if [ -z "$batocera_major" ]; then
    dialog --title "$DISPLAY_NAME" --msgbox "Could not read the Batocera version. Exiting." 8 60
    exit 1
fi
if [ "$batocera_major" -ge 44 ]; then
    launcher="batocera-launch"
else
    launcher="emulatorlauncher"
fi
if ! command -v "$launcher" >/dev/null; then
    dialog --title "$DISPLAY_NAME" --msgbox "Batocera $batocera_major should have $launcher, but it is missing. Exiting." 8 60
    exit 1
fi
echo "Launcher: $launcher"

# Step 2: Download the AppImage
# Quiver keeps its library in $APP_DIR (4.x in data/, 3.x beside the AppImage),
# so reinstalling only replaces the AppImage and keeps the library.
echo "Downloading $DISPLAY_NAME AppImage from $appimage_url..."
mkdir -p "$APP_DIR"
wget -q --show-progress -O "$APP_DIR/${APP_NAME,,}.AppImage.tmp" "$appimage_url"

if [ $? -ne 0 ] || [ ! -s "$APP_DIR/${APP_NAME,,}.AppImage.tmp" ]; then
    dialog --title "$DISPLAY_NAME" --msgbox "Failed to download $DISPLAY_NAME AppImage." 8 60
    rm -f "$APP_DIR/${APP_NAME,,}.AppImage.tmp"
    exit 1
fi

mv -f "$APP_DIR/${APP_NAME,,}.AppImage.tmp" "$APP_DIR/${APP_NAME,,}.AppImage"
chmod a+x "$APP_DIR/${APP_NAME,,}.AppImage"
echo "$DISPLAY_NAME AppImage downloaded and marked as executable."

# Which Quiver this is: 4.x keeps its library in $APP_DIR/data (QUIVER_DATA,
# set by Launcher and run-app.sh), 3.x beside the AppImage
release_tag=$(echo "$appimage_url" | sed -n 's#.*/releases/download/\([^/]*\)/.*#\1#p')
quiver_major=$(echo "$release_tag" | sed -n 's/^v\{0,1\}\([0-9]*\).*/\1/p')
echo "Quiver Launcher release: ${release_tag:-unknown}"

# Tell BUA's Updater which release was installed (only when BUA runs this
# installer with its updater package; otherwise bua_register isn't defined).
# x86_64 only: arm64 stays on the last release with an arm64 AppImage (3.x),
# so the Updater would keep offering the newer release it can't install.
if [ "$arch" == "x86_64" ] && [ -n "$release_tag" ] && declare -F bua_register >/dev/null 2>&1; then
    bua_register "$release_tag" "github_release" "${REPO%%/*}" "${REPO#*/}" "custom" "" "" "" "$release_tag"
fi

# Step 3: Default settings
# - Start fullscreen (ES apps run without a window manager)
# - x86_64: run Windows apps through Batocera's Wine
# Only settings that are still unset are written; Quiver fills in the rest.
echo "Configuring $DISPLAY_NAME settings..."
if [ "${quiver_major:-0}" -ge 4 ]; then
python3 - "$APP_DIR/data/settings.json" "$arch" <<'PYEOF'
import json, os, sys
path, arch = sys.argv[1], sys.argv[2]
os.makedirs(os.path.dirname(path), exist_ok=True)
try:
    with open(path, encoding="utf-8-sig") as f:
        settings = json.load(f)
except (OSError, ValueError):
    # First start: fullscreen, in TV mode (made for a controller)
    settings = {"fullscreen": True, "tvMode": "on"}
    if arch == "x86_64":
        # Wine (bin/wine finds Batocera's), not a Proton from a Steam install
        settings["windowsRunner"] = {"kind": "wine"}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
PYEOF
else
python3 - "$APP_DIR/settings.json" "$arch" <<'PYEOF'
import json, sys
path, arch = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8-sig") as f:
        settings = json.load(f)
    new_install = False
except (OSError, ValueError):
    settings, new_install = {}, True
if new_install:
    settings["StartFullscreen"] = True
if arch == "x86_64" and not settings.get("LinuxWindowsLaunchCommand"):
    settings["LinuxWindowsLaunchCommand"] = "batocera-wine windows play {exe}"
with open(path, "w", encoding="utf-8") as f:
    json.dump(settings, f, indent=2)
PYEOF
fi

# Step 4: Download helper scripts
# Launcher starts Quiver; run-app.sh / stop-app.sh start and close a Quiver 4
# app from ES; bin/wine lets Quiver 4 find Batocera's Wine
echo "Downloading $DISPLAY_NAME helper scripts..."
mkdir -p "$LOGS_DIR" "$APP_DIR/bin"
for script in Launcher create-quiver-launchers.sh run-app.sh stop-app.sh; do
    wget -q --show-progress -O "$APP_DIR/$script" "${SCRIPTS_BASE_URL}/$script"
    chmod +x "$APP_DIR/$script"
done
if [ "$arch" == "x86_64" ]; then
    wget -q --show-progress -O "$APP_DIR/bin/wine" "${SCRIPTS_BASE_URL}/wine"
    chmod +x "$APP_DIR/bin/wine"
fi

# Step 5: EmulationStation system
echo "Downloading EmulationStation config..."
mkdir -p "$ES_CONFIG_DIR"
wget -q --show-progress -O "$ES_CONFIG_DIR/es_systems_quiver.cfg" "${SCRIPTS_BASE_URL}/es_systems_quiver.cfg"
wget -q --show-progress -O "$ES_CONFIG_DIR/es_features_quiver.cfg" "${SCRIPTS_BASE_URL}/es_features_quiver.cfg"
if [ "$launcher" = "batocera-launch" ]; then
    sed -i 's|<command>emulatorlauncher |<command>batocera-launch |' "$ES_CONFIG_DIR/es_systems_quiver.cfg"
fi

# Use sh emulator so .sh launchers run through configgen (enables videomode, etc.)
sed -i '/^quiver\.emulator=/d; /^quiver\.core=/d' "$BATOCERA_CONF" 2>/dev/null || true
echo "quiver.emulator=sh" >> "$BATOCERA_CONF"
echo "quiver.core=sh" >> "$BATOCERA_CONF"
# No bezel by default: otherwise Batocera puts its default bezel around
# Quiver and its apps. A bezel setting already chosen in ES is kept.
grep -q "^quiver\.bezel=" "$BATOCERA_CONF" 2>/dev/null || echo "quiver.bezel=none" >> "$BATOCERA_CONF"

# Step 6: Quiver Launcher entry in the quiver system
echo "Creating $DISPLAY_NAME launcher..."
mkdir -p "$ROMS_DIR/images"
cat << EOF > "$MAIN_SCRIPT"
#!/bin/bash
$APP_DIR/Launcher "\$@"
EOF
chmod +x "$MAIN_SCRIPT"

# Hotkey + Start closes Quiver; all other buttons are left to Quiver's own
# gamepad support
echo "Downloading key mapping file..."
curl -fL -o "${MAIN_SCRIPT}.keys" "${SCRIPTS_BASE_URL}/${APP_NAME}.sh.keys"

echo "Downloading $DISPLAY_NAME logo..."
curl -fL -o "$LOGO_PATH" "$LOGO_URL" || rm -f "$LOGO_PATH"
# The quiver system's logo: ES reads theme.xml on top of the chosen theme.
# Without these files the system keeps the theme's Linux logo.
curl -fL --retry 3 --retry-all-errors -o "$WORDMARK_PATH.tmp" "$WORDMARK_URL" && mv -f "$WORDMARK_PATH.tmp" "$WORDMARK_PATH"
curl -fL --retry 3 --retry-all-errors -o "$ROMS_DIR/theme.xml.tmp" "${SCRIPTS_BASE_URL}/theme.xml" && mv -f "$ROMS_DIR/theme.xml.tmp" "$ROMS_DIR/theme.xml"
rm -f "$WORDMARK_PATH.tmp" "$ROMS_DIR/theme.xml.tmp"

echo "Adding $DISPLAY_NAME to gamelist.xml..."
if [[ ! -f "$GAME_LIST" ]]; then
    echo '<?xml version="1.0" encoding="UTF-8"?>' > "$GAME_LIST"
    echo '<gameList>' >> "$GAME_LIST"
    echo '</gameList>' >> "$GAME_LIST"
fi
xmlstarlet ed -d "/gameList/game[path='./${APP_NAME}.sh']" \
  -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./${APP_NAME}.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "$DISPLAY_NAME" \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/${APP_NAME,,}-logo.png" \
  "$GAME_LIST" > "$GAME_LIST.tmp" && mv "$GAME_LIST.tmp" "$GAME_LIST"

# Launchers for apps already in the library (reinstall)
"$APP_DIR/create-quiver-launchers.sh" --once

# Step 7: Desktop entry (F1 > Applications and the desktop's app menu). It runs
# the same Launcher as the ES entry, so apps installed from there get their ES
# launchers too. Kept on /userdata and put back at boot.
echo "Creating desktop entry..."
desktop_file="/usr/share/applications/QuiverLauncher.desktop"
persistent_desktop="/userdata/system/configs/${APP_NAME,,}/QuiverLauncher.desktop"
restore_script="/userdata/system/configs/${APP_NAME,,}/restore_desktop_entry.sh"
mkdir -p "/userdata/system/configs/${APP_NAME,,}"
cat <<DESKTOP > "$persistent_desktop"
[Desktop Entry]
Version=1.0
Type=Application
Name=$DISPLAY_NAME
Exec=$APP_DIR/Launcher
Icon=$LOGO_PATH
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
chmod +x "$persistent_desktop"
cp -f "$persistent_desktop" "$desktop_file"
chmod +x "$desktop_file"
cat <<RESTORE > "$restore_script"
#!/bin/bash
if [ ! -f "$desktop_file" ]; then
    cp "$persistent_desktop" "$desktop_file"
    chmod +x "$desktop_file"
fi
RESTORE
chmod +x "$restore_script"
touch /userdata/system/custom.sh
if ! grep -q "$restore_script" /userdata/system/custom.sh; then
    echo "bash \"$restore_script\" &" >> /userdata/system/custom.sh
fi
chmod +x /userdata/system/custom.sh

dialog --title "$DISPLAY_NAME Installed" --msgbox \
"$DISPLAY_NAME has been installed!\n\nOpen it from the Quiver Launcher system in EmulationStation, or from F1 > Applications.\n\nApps you install with it get their own entry in the same system after you close Quiver.\n\nHotkey + Start closes Quiver or a running app." \
14 60

# Finish: new system, EmulationStation must restart to show it
killall -9 emulationstation
