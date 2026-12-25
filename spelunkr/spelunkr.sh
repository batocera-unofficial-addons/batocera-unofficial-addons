#!/bin/bash
# SPELUNKR: free 24/7 retro cable TV from spelunkr.tv and the Internet Archive.
# Installs SPELUNKR for PC (unofficial, by Weigh13, GPL-3.0), a native Linux
# app with full controller support: https://github.com/Weigh13/spelunkr-pc
# Adds a Ports entry and an F1 Applications entry. x86_64 only (the app has
# no ARM build).
#
# The app is built on Ubuntu 24.04 and needs FFmpeg 6, which Batocera
# doesn't ship. BUA hosts those libraries, taken unchanged from Ubuntu 24.04
# (made by extra/build-libs.sh), and the launcher uses only the ones the
# system lacks.

# Variables to update for different apps
APP_NAME="Spelunkr"
REPO="Weigh13/spelunkr-pc"
AMD_SUFFIX="linux.tar.gz"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main"
LIBS_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/releases/download/AppImages/spelunkr-libs.tar.xz"
LOGO_URL="${BUA_RAW}/spelunkr/extra/spelunkr-logo.png"
KEYS_URL="${BUA_RAW}/spelunkr/extra/Spelunkr.sh.keys"

# -----------------------------------------------------------------------------------------------------------------

ADDONS_DIR="/userdata/system/add-ons"
APP_DIR="${ADDONS_DIR}/spelunkr"
PORTS_DIR="/userdata/roms/ports"
LOGS_DIR="/userdata/system/logs"
GAME_LIST="${PORTS_DIR}/gamelist.xml"
PORT_SCRIPT="${PORTS_DIR}/${APP_NAME}.sh"
LOGO_PATH="${PORTS_DIR}/images/spelunkr-logo.png"
CONFIG_DIR="/userdata/system/configs/spelunkr"
DESKTOP_FILE="/usr/share/applications/${APP_NAME}.desktop"
PERSISTENT_DESKTOP="${CONFIG_DIR}/${APP_NAME}.desktop"
RESTORE_SCRIPT="${CONFIG_DIR}/restore_desktop_entry.sh"
CUSTOM_STARTUP="/userdata/system/custom.sh"
TMP_DIR="/userdata/system/.spelunkr-install"

# Step 1: Detect system architecture
echo "Detecting system architecture..."
arch=$(uname -m)

if [ "$arch" == "x86_64" ]; then
    echo "Architecture: x86_64 detected."
    app_url=$(curl -s https://api.github.com/repos/Weigh13/spelunkr-pc/releases/latest | jq -r ".assets[] | select(.name | endswith(\"$AMD_SUFFIX\")) | .browser_download_url")
else
    echo "SPELUNKR for PC has no build for $arch. Exiting."
    exit 1
fi

if [ -z "$app_url" ]; then
    echo "No SPELUNKR for PC Linux release found. Exiting."
    exit 1
fi

# Step 2: Download the app and the libraries it needs
rm -rf "$TMP_DIR"
mkdir -p "$TMP_DIR"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "Downloading $APP_NAME from $app_url..."
if ! wget -q --show-progress -O "$TMP_DIR/app.tar.gz" "$app_url"; then
    echo "Failed to download $APP_NAME."
    exit 1
fi
echo "Downloading the libraries $APP_NAME needs..."
if ! wget -q --show-progress -O "$TMP_DIR/libs.tar.xz" "$LIBS_URL"; then
    echo "Failed to download the $APP_NAME libraries."
    exit 1
fi

mkdir -p "$TMP_DIR/app" "$TMP_DIR/libs"
if ! tar -xzf "$TMP_DIR/app.tar.gz" -C "$TMP_DIR/app" || ! tar -xJf "$TMP_DIR/libs.tar.xz" -C "$TMP_DIR/libs"; then
    echo "Failed to unpack $APP_NAME."
    exit 1
fi
app_src=$(dirname "$(find "$TMP_DIR/app" -type f -name spelunkr | head -n 1)")
if [ ! -f "$app_src/spelunkr" ] || [ ! -d "$TMP_DIR/libs/spelunkr-libs/libs" ]; then
    echo "The $APP_NAME download doesn't look right. Exiting."
    exit 1
fi

# Step 3: Install the program files. Settings, favorites and screenshots are
# in ${APP_DIR}/home (the launcher's HOME) and are kept.
pkill -x spelunkr 2>/dev/null
mkdir -p "$APP_DIR"
rm -rf "${APP_DIR:?}/spelunkr" "${APP_DIR:?}/assets" "${APP_DIR:?}/bundled-libs" "${APP_DIR:?}/lib"
cp -a "$app_src/." "$APP_DIR/"
mv "$TMP_DIR/libs/spelunkr-libs" "$APP_DIR/bundled-libs"
chmod a+x "$APP_DIR/spelunkr"
echo "$APP_NAME installed in $APP_DIR."

# Tell BUA's Updater which release was installed (only when BUA runs this
# installer with its updater package; otherwise bua_register isn't defined).
release_tag=$(echo "$app_url" | sed -n 's#.*/releases/download/\([^/]*\)/.*#\1#p')
if [ -n "$release_tag" ] && declare -F bua_register >/dev/null 2>&1; then
    bua_register "$release_tag" "github_release" "${REPO%%/*}" "${REPO#*/}" "custom" "" "" "" "$release_tag"
fi

# Start in full screen on a fresh install (F or F11 switches in the app)
SETTINGS="$APP_DIR/home/.local/share/TheLogicalShaman/SPELUNKR/settings.txt"
if [ ! -f "$SETTINGS" ]; then
    mkdir -p "$(dirname "$SETTINGS")"
    echo "fullscreen=1" > "$SETTINGS"
fi

# Create persistent log directory
mkdir -p "$LOGS_DIR"

# Step 4: Create the app launch script
echo "Creating $APP_NAME script in Ports..."
mkdir -p "$PORTS_DIR"
cat << 'EOF' > "$PORT_SCRIPT"
#!/bin/bash
# SPELUNKR for PC, installed by BUA's spelunkr.sh

app_dir="/userdata/system/add-ons/spelunkr"
log_file="/userdata/system/logs/spelunkr.log"

export HOME="${app_dir}/home"
export DISPLAY="${DISPLAY:-:0.0}"

# The bundled Ubuntu libraries, minus the ones this Batocera has itself, so
# its own graphics and audio libraries are used. Worked out again after a
# Batocera update.
version="$(cat /usr/share/batocera/batocera.version 2>/dev/null)"
if [ ! -d "${app_dir}/lib" ] || [ "$(cat "${app_dir}/lib/.batocera-version" 2>/dev/null)" != "${version}" ]; then
    rm -rf "${app_dir}/lib"
    mkdir -p "${app_dir}/lib"
    for lib in "${app_dir}"/bundled-libs/libs/*; do
        name="${lib##*/}"
        [ -e "/usr/lib/${name}" ] || [ -e "/lib/${name}" ] || ln -s "${lib}" "${app_dir}/lib/${name}"
    done
    echo "${version}" > "${app_dir}/lib/.batocera-version"
fi
export LD_LIBRARY_PATH="${app_dir}/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"

mkdir -p "${log_file%/*}"
echo "$(date): Launching SPELUNKR" > "${log_file}"

if [ -x "${app_dir}/spelunkr" ]; then
    cd "${app_dir}"
    "${app_dir}/spelunkr" "$@" >> "${log_file}" 2>&1
    echo "SPELUNKR exited." >> "${log_file}"
else
    echo "SPELUNKR not found or not executable." >> "${log_file}"
    exit 1
fi
EOF

chmod +x "$PORT_SCRIPT"

# The app reads the controller itself; the .keys file only adds Hotkey+Start
# to quit
echo "Downloading keys file..."
curl -fsSL -o "${PORT_SCRIPT}.keys" "$KEYS_URL" || echo "Could not download the keys file; Hotkey+Start won't quit $APP_NAME."

# Step 5: Download the logo and add the gamelist entry
echo "Downloading $APP_NAME logo..."
mkdir -p "${PORTS_DIR}/images"
curl -fsSL -o "$LOGO_PATH" "$LOGO_URL" || cp "$APP_DIR/assets/icon.png" "$LOGO_PATH"
[ -f "$GAME_LIST" ] || printf '<?xml version="1.0"?>\n<gameList/>\n' > "$GAME_LIST"
echo "Adding $APP_NAME to gamelist.xml..."
xmlstarlet ed -d "/gameList/game[path='./${APP_NAME}.sh']" -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./${APP_NAME}.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "SPELUNKR" \
  -s "/gameList/game[last()]" -t elem -n "desc" -v "Free 24/7 retro cable TV from spelunkr.tv and the Internet Archive, with the TV guide, chat and reactions. SPELUNKR for PC, an unofficial app by Weigh13." \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/spelunkr-logo.png" \
  "$GAME_LIST" > "$GAME_LIST.tmp" && mv "$GAME_LIST.tmp" "$GAME_LIST"

# Step 6: F1 Applications entry, restored at every boot
echo "Creating $APP_NAME desktop entry..."
mkdir -p "$CONFIG_DIR"
cp "$LOGO_PATH" "$CONFIG_DIR/icon.png"
cat << EOF > "$PERSISTENT_DESKTOP"
[Desktop Entry]
Version=1.0
Type=Application
Name=SPELUNKR
Comment=Retro cable TV from spelunkr.tv
Exec=${PORT_SCRIPT}
Icon=${CONFIG_DIR}/icon.png
Terminal=false
Categories=Game;batocera.linux;
EOF
chmod +x "$PERSISTENT_DESKTOP"
cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
chmod +x "$DESKTOP_FILE"

cat << EOF > "$RESTORE_SCRIPT"
#!/bin/bash
# Restore ${APP_NAME} desktop entry
if [ ! -f "$DESKTOP_FILE" ]; then
    cp "$PERSISTENT_DESKTOP" "$DESKTOP_FILE"
    chmod +x "$DESKTOP_FILE"
fi
EOF
chmod +x "$RESTORE_SCRIPT"

touch "$CUSTOM_STARTUP"
if ! grep -qF "$RESTORE_SCRIPT" "$CUSTOM_STARTUP"; then
    echo "bash \"$RESTORE_SCRIPT\" &" >> "$CUSTOM_STARTUP"
fi
chmod +x "$CUSTOM_STARTUP"

# Step 7: Refresh the Ports menu
echo "Refreshing Ports menu..."
curl -s http://127.0.0.1:1234/reloadgames >/dev/null

echo
echo "Installation complete! You can now launch $APP_NAME from the Ports menu or F1 > Applications."
