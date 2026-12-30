#!/bin/bash
# Installer for RecompLauncher (https://github.com/elripalda/RecompLauncher):
# finds, installs and plays PC recomps of console games. Adds a Recomp system
# to EmulationStation with a launcher for every recomp installed in it, and
# Recomp Settings (F1 > Applications), which can also list each recomp in the
# console it came from.

APP_NAME="RecompLauncher"
REPO="elripalda/RecompLauncher"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
SRC="${RECOMP_SRC:-${BUA_RAW}/recomplauncher/extra}"   # RECOMP_SRC: another source, for testing

APP_DIR="/userdata/system/add-ons/recomplauncher"
APP_IMAGE="${APP_DIR}/recomplauncher.AppImage"
CONF_DIR="/userdata/system/configs/recomplauncher"
ES_CONFIG_DIR="/userdata/system/configs/emulationstation"
ROMS_DIR="/userdata/roms/recomp"
GAME_LIST="${ROMS_DIR}/gamelist.xml"
BATOCERA_CONF="/userdata/system/batocera.conf"
CUSTOM_SH="/userdata/system/custom.sh"

fail() {
    echo "ERROR: $1"
    dialog --title "${APP_NAME}" --msgbox "$1" 9 64 2>/dev/null
    exit 1
}

# Step 1: What this Batocera has
[ "$(uname -m)" = "x86_64" ] || fail "${APP_NAME} is only made for x86_64 PCs."
python3 -c "import pygame" 2>/dev/null || fail "${APP_NAME} needs python3 with pygame, which this Batocera does not have."
# Batocera 44 replaced emulatorlauncher with batocera-launch
if command -v batocera-launch >/dev/null; then
    launcher="batocera-launch"
elif command -v emulatorlauncher >/dev/null; then
    launcher="emulatorlauncher"
else
    fail "This Batocera has neither batocera-launch nor emulatorlauncher."
fi

# Step 2: This add-on's own files, to a temporary folder first so a failed
# download leaves an installed copy as it was
echo "Downloading ${APP_NAME}'s helper scripts..."
mkdir -p "${APP_DIR}/tools" "${CONF_DIR}" "${ES_CONFIG_DIR}" "${ROMS_DIR}/images"
tmp="$(mktemp -d "${APP_DIR}/.install.XXXXXX")" || fail "Could not write to ${APP_DIR}."
trap 'rm -rf "${tmp}"' EXIT
for f in Launcher env.sh run-app.sh stop-app.sh wine recomp_sync.py recomp_settings.py \
         RecompLauncher.sh.keys es_systems_recomp.cfg es_features_recomp.cfg recomplauncher-logo.png \
         recomplauncher-wordmark.png theme.xml; do
    curl -fsSL --retry 3 -o "${tmp}/${f}" "${SRC}/${f}" || fail "Could not download ${f}. Check the network and try again."
done
python3 -c 'import ast,sys; [ast.parse(open(p,encoding="utf-8").read()) for p in sys.argv[1:]]' \
    "${tmp}/recomp_sync.py" "${tmp}/recomp_settings.py" || fail "The downloaded scripts are damaged. Try again."

# Step 3: RecompLauncher itself. Every release so far is marked as a beta, so
# this takes the newest one with an AppImage, beta or not.
echo "Looking for the newest ${APP_NAME}..."
release="$(curl -fsSL "https://api.github.com/repos/${REPO}/releases?per_page=15" | jq -r '
    first(.[] | select(.draft | not) | .tag_name as $t | .assets[]
          | select(.name | endswith("_amd64.AppImage"))
          | "\($t) \(.browser_download_url) \(.digest // "")") // empty')"
read -r tag url digest <<< "${release}"
[ -n "${url}" ] || fail "Could not find ${APP_NAME}'s AppImage on GitHub. Try again later."
sum="${digest#sha256:}"
if [ -n "${sum}" ] && [ -f "${APP_IMAGE}" ] && [ "$(sha256sum "${APP_IMAGE}" | cut -d' ' -f1)" = "${sum}" ]; then
    echo "${APP_NAME} ${tag} is already here."
else
    echo "Downloading ${APP_NAME} ${tag}..."
    wget -q --show-progress -O "${tmp}/app" "${url}" || fail "Could not download ${APP_NAME}. Check the network and free space."
    if [ -n "${sum}" ] && [ "$(sha256sum "${tmp}/app" | cut -d' ' -f1)" != "${sum}" ]; then
        fail "The ${APP_NAME} download doesn't match its checksum. Try again."
    fi
    mv -f "${tmp}/app" "${APP_IMAGE}" || fail "Could not write to ${APP_DIR}."
fi
chmod 755 "${APP_IMAGE}"

# Step 4: Put the scripts in place
for f in Launcher env.sh run-app.sh stop-app.sh recomp_sync.py recomp_settings.py; do
    mv -f "${tmp}/${f}" "${APP_DIR}/${f}" || fail "Could not write to ${APP_DIR}."
    chmod 755 "${APP_DIR}/${f}"
done
mv -f "${tmp}/wine" "${APP_DIR}/tools/wine" || fail "Could not write to ${APP_DIR}."
chmod 755 "${APP_DIR}/tools/wine"
cp -f "${tmp}/recomplauncher-logo.png" "${ROMS_DIR}/images/recomplauncher-logo.png"
mv -f "${tmp}/recomplauncher-logo.png" "${APP_DIR}/icon.png"
# The Recomp system's logo: ES reads theme.xml on top of the chosen theme
mv -f "${tmp}/recomplauncher-wordmark.png" "${ROMS_DIR}/images/recomplauncher-wordmark.png"
mv -f "${tmp}/theme.xml" "${ROMS_DIR}/theme.xml"

# Step 5: The Recomp system
echo "Adding the Recomp system to EmulationStation..."
sed "s|<command>emulatorlauncher |<command>${launcher} |" "${tmp}/es_systems_recomp.cfg" > "${ES_CONFIG_DIR}/es_systems_recomp.cfg"
cp -f "${tmp}/es_features_recomp.cfg" "${ES_CONFIG_DIR}/es_features_recomp.cfg"
sed -i '/^recomp\.emulator=/d; /^recomp\.core=/d' "${BATOCERA_CONF}"
printf 'recomp.emulator=sh\nrecomp.core=sh\n' >> "${BATOCERA_CONF}"
# No bezel around recomps, unless one was chosen in ES
grep -q '^recomp\.bezel=' "${BATOCERA_CONF}" || echo "recomp.bezel=none" >> "${BATOCERA_CONF}"

cat > "${ROMS_DIR}/RecompLauncher.sh" <<EOF
#!/bin/bash
exec ${APP_DIR}/Launcher --bigpicture
EOF
chmod 755 "${ROMS_DIR}/RecompLauncher.sh"
cp -f "${tmp}/RecompLauncher.sh.keys" "${ROMS_DIR}/RecompLauncher.sh.keys"
[ -s "${GAME_LIST}" ] || printf '<?xml version="1.0"?>\n<gameList>\n</gameList>\n' > "${GAME_LIST}"
# Only if it's missing: ES keeps favourites, play counts and edits in the entry
if ! xmlstarlet sel -t -v "/gameList/game[path='./RecompLauncher.sh']/path" "${GAME_LIST}" 2>/dev/null | grep -q .; then
    xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
        -s "/gameList/game[last()]" -t elem -n "path" -v "./RecompLauncher.sh" \
        -s "/gameList/game[last()]" -t elem -n "name" -v "${APP_NAME}" \
        -s "/gameList/game[last()]" -t elem -n "desc" -v "Find, install, update and play PC recomps of console games. You need your own copy of each game." \
        -s "/gameList/game[last()]" -t elem -n "image" -v "./images/recomplauncher-logo.png" \
        "${GAME_LIST}" > "${GAME_LIST}.tmp" && mv -f "${GAME_LIST}.tmp" "${GAME_LIST}"
    rm -f "${GAME_LIST}.tmp"
fi

# Launchers for recomps already in the library (reinstall)
python3 "${APP_DIR}/recomp_sync.py"
rm -f "${APP_DIR}/.restart-es"   # this installer restarts EmulationStation itself

# Step 6: F1 > Applications, put back at boot (/usr is reset on every start)
cat > "${CONF_DIR}/RecompLauncher.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=RecompLauncher
Exec=${APP_DIR}/Launcher
Icon=${APP_DIR}/icon.png
Terminal=false
Categories=Game;batocera.linux;
EOF
cat > "${CONF_DIR}/RecompSettings.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Recomp Settings
Exec=${APP_DIR}/recomp_settings.py
Icon=${APP_DIR}/icon.png
Terminal=false
Categories=Game;batocera.linux;
EOF
cat > "${CONF_DIR}/restore.sh" <<EOF
#!/bin/bash
# At boot: the F1 entries, and what each console accepts (a Batocera update
# can change it)
cp -f ${CONF_DIR}/*.desktop /usr/share/applications/
python3 ${APP_DIR}/recomp_sync.py --boot >> /userdata/system/logs/recomplauncher.log 2>&1
EOF
chmod 755 "${CONF_DIR}/"*
cp -f "${CONF_DIR}/"*.desktop /usr/share/applications/
LINE="bash \"${CONF_DIR}/restore.sh\" &"
[ -f "${CUSTOM_SH}" ] || echo "#!/bin/bash" > "${CUSTOM_SH}"
grep -qxF "${LINE}" "${CUSTOM_SH}" || echo "${LINE}" >> "${CUSTOM_SH}"
chmod +x "${CUSTOM_SH}"

# Tell BUA's Updater which release was installed (only defined when BUA runs
# this installer with its updater package)
if declare -F bua_register >/dev/null 2>&1; then
    bua_register "${tag}" "github_release" "${REPO%%/*}" "${REPO#*/}" "custom" "" "" "" "${tag}"
fi

dialog --title "${APP_NAME} Installed" --msgbox \
"${APP_NAME} is in the new Recomp system, and in F1 > Applications.\n\nRecomps you install get their own entry in Recomp. To also list them in the console they came from (PlayStation, N64...), open F1 > Applications > Recomp Settings.\n\nHotkey + Start closes ${APP_NAME} or a running recomp.\n\nEmulationStation restarts now." \
17 64 2>/dev/null

# A new system: EmulationStation must restart to show it
killall -9 emulationstation
