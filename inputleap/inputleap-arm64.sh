#!/bin/bash
# BUA Installer: Input Leap for Batocera arm64 (Flathub aarch64 build)
# Needs the BUA Flatpak add-on (Batocera arm64 has no Flatpak of its own).

APPNAME="InputLeap"
APP_ID="io.github.input_leap.input-leap"
FLATPAK="/userdata/system/add-ons/flatpak/bin/flatpak"
FLATPAK_UPDATE="/userdata/system/add-ons/flatpak/bin/batocera-flatpak-update"
FLATPAK_GAMELIST="/userdata/roms/flatpak/gamelist.xml"
ICON_URL="https://raw.githubusercontent.com/input-leap/input-leap/master/res/input-leap.png"
ICON_PATH="/userdata/system/add-ons/${APPNAME,,}/extra/${APPNAME,,}-icon.png"
DESKTOP_ENTRY="/userdata/system/configs/${APPNAME,,}/${APPNAME,,}.desktop"
DESKTOP_DIR="/usr/share/applications"
RESTORE_SCRIPT="/userdata/system/configs/${APPNAME,,}/restore_desktop_entry.sh"
CUSTOM_SCRIPT="/userdata/system/custom.sh"

if [ "$(uname -m)" != "aarch64" ]; then
    dialog --title "Input Leap" --msgbox "This installer is for Batocera arm64. Use the regular Input Leap add-on on x86_64." 8 60
    exit 1
fi

if [ ! -x "$FLATPAK" ]; then
    dialog --title "Input Leap" --msgbox "Input Leap needs the Flatpak add-on.\n\nInstall Flatpak from the BUA menu (System Utilities) first, then install Input Leap again." 10 60
    exit 1
fi

mkdir -p "/userdata/system/add-ons/${APPNAME,,}/extra" "/userdata/system/configs/${APPNAME,,}"

echo "[+] Installing Input Leap via Flatpak..."
"$FLATPAK" remote-add --system --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo

if ! "$FLATPAK" info --system "$APP_ID" >/dev/null 2>&1; then
    echo "[+] Pulling Input Leap from Flathub (the first Flatpak app also downloads its runtime)..."
    "$FLATPAK" install --system -y --noninteractive flathub "$APP_ID"
else
    echo "[*] Input Leap already installed, skipping download."
fi

if ! "$FLATPAK" info --system "$APP_ID" >/dev/null 2>&1; then
    dialog --title "Input Leap" --msgbox "Input Leap could not be installed from Flathub." 8 60
    exit 1
fi

echo "Updating Flatpak applications list..."
"$FLATPAK_UPDATE" &> /dev/null

# Hide the Applications entry: Input Leap is started from F1 > Applications
if command -v xmlstarlet &> /dev/null; then
    mkdir -p "$(dirname "$FLATPAK_GAMELIST")"
    [ -f "$FLATPAK_GAMELIST" ] || echo "<gameList />" > "$FLATPAK_GAMELIST"
    xmlstarlet ed --inplace \
        -d "/gameList/game[path='./Input Leap.flatpak']" \
        -s "/gameList" -t elem -n game \
        -s "/gameList/game[last()]" -t elem -n path -v "./Input Leap.flatpak" \
        -s "/gameList/game[last()]" -t elem -n name -v "Input Leap" \
        -s "/gameList/game[last()]" -t elem -n image -v "./images/Input Leap.png" \
        -s "/gameList/game[last()]" -t elem -n hidden -v "true" \
        -s "/gameList/game[last()]" -t elem -n lang -v "en" \
        "$FLATPAK_GAMELIST"
fi

# Desktop entry (F1 > Applications), restored at boot
curl -fL -o "$ICON_PATH" "$ICON_URL"
cat << EOF > "$DESKTOP_ENTRY"
[Desktop Entry]
Version=1.0
Type=Application
Name=Input Leap
Exec=$FLATPAK run $APP_ID
Icon=${ICON_PATH}
Terminal=false
Categories=Utility;batocera.linux;
EOF
chmod +x "$DESKTOP_ENTRY"
cp -f "$DESKTOP_ENTRY" "${DESKTOP_DIR}/${APPNAME,,}.desktop"
chmod +x "${DESKTOP_DIR}/${APPNAME,,}.desktop"

cat << EOF > "$RESTORE_SCRIPT"
#!/bin/bash
if [ ! -f "${DESKTOP_DIR}/${APPNAME,,}.desktop" ]; then
    cp "${DESKTOP_ENTRY}" "${DESKTOP_DIR}/${APPNAME,,}.desktop"
    chmod +x "${DESKTOP_DIR}/${APPNAME,,}.desktop"
fi
EOF
chmod +x "$RESTORE_SCRIPT"
[ -f "$CUSTOM_SCRIPT" ] || echo "#!/bin/bash" > "$CUSTOM_SCRIPT"
if ! grep -qF "$RESTORE_SCRIPT" "$CUSTOM_SCRIPT"; then
    echo "\"$RESTORE_SCRIPT\" &" >> "$CUSTOM_SCRIPT"
fi
chmod a+x "$CUSTOM_SCRIPT"

echo "[+] Input Leap setup complete. Start it from F1 > Applications."
sleep 5
