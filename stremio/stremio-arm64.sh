#!/bin/bash
# BUA Installer: Stremio for Batocera arm64 (Flathub aarch64 build)
# Needs the BUA Flatpak add-on (Batocera arm64 has no Flatpak of its own).

APPNAME="Stremio"
APP_ID="com.stremio.Stremio"
FLATPAK="/userdata/system/add-ons/flatpak/bin/flatpak"
FLATPAK_UPDATE="/userdata/system/add-ons/flatpak/bin/batocera-flatpak-update"
PORTS_DIR="/userdata/roms/ports"
FLATPAK_GAMELIST="/userdata/roms/flatpak/gamelist.xml"
PORTS_GAMELIST="${PORTS_DIR}/gamelist.xml"
LOGO_URL="https://blog.stremio.com/wp-content/uploads/2023/08/Stremio-logo-dark-background-1024x570.png"
LAUNCHER="${PORTS_DIR}/${APPNAME,,}.sh"
PORTS_IMAGE_PATH="${PORTS_DIR}/images/${APPNAME,,}.png"
KEYS_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/netflix/extra/Netflix.sh.keys"
KEYS_PATH="${PORTS_DIR}/${APPNAME,,}.sh.keys"
LOGFILE="/tmp/${APPNAME,,}_install.log"

if [ "$(uname -m)" != "aarch64" ]; then
    dialog --title "$APPNAME" --msgbox "This installer is for Batocera arm64. Use the regular Stremio add-on on x86_64." 8 60
    exit 1
fi

if [ ! -x "$FLATPAK" ]; then
    dialog --title "$APPNAME" --msgbox "Stremio needs the Flatpak add-on.\n\nInstall Flatpak from the BUA menu (System Utilities) first, then install Stremio again." 10 60
    exit 1
fi

if ! command -v xmlstarlet &> /dev/null; then
    dialog --title "$APPNAME" --msgbox "xmlstarlet is not installed. Please install xmlstarlet before running this script." 8 60
    exit 1
fi

# Progress bar from the percentages flatpak writes to the log
show_progress_bar_from_log() {
    local LOGFILE=$1
    local PROGRESS=0
    while kill -0 "$2" 2>/dev/null; do
        if [ -f "$LOGFILE" ]; then
            PROGRESS=$(grep -oE '[0-9]+%' "$LOGFILE" | tail -n 1 | tr -d '%')
            [ -z "$PROGRESS" ] && PROGRESS=0
            printf "\r[%-50s] %d%%" "$(printf '#%.0s' $(seq 1 $((PROGRESS / 2))))" "$PROGRESS"
        fi
        sleep 0.5
    done
    printf "\r[%-50s] 100%%\n" "$(printf '#%.0s' $(seq 1 50))"
}

install_stremio() {
    echo "Adding Flathub repository..."
    "$FLATPAK" remote-add --system --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo

    echo "Installing Stremio (the first Flatpak app also downloads its runtime, this can take a while)..."
    "$FLATPAK" install --system -y --noninteractive flathub "$APP_ID" &> "$LOGFILE" &
    local PID=$!
    show_progress_bar_from_log "$LOGFILE" $PID
    wait $PID

    if ! "$FLATPAK" info --system "$APP_ID" &> /dev/null; then
        tail -n 20 "$LOGFILE"
        dialog --title "$APPNAME" --msgbox "Stremio could not be installed from Flathub.\n\nSee $LOGFILE for details." 10 60
        exit 1
    fi

    echo "Updating Flatpak applications list..."
    "$FLATPAK_UPDATE" &> /dev/null
}

# Hide the Applications entry: Stremio is started from Ports
update_flatpak_gamelist() {
    echo "Updating flatpak gamelist.xml with Stremio entry..."
    mkdir -p "$(dirname "$FLATPAK_GAMELIST")"
    [ -f "$FLATPAK_GAMELIST" ] || echo "<gameList />" > "$FLATPAK_GAMELIST"
    xmlstarlet ed --inplace \
        -d "/gameList/game[path='./Stremio.flatpak']" \
        -s "/gameList" -t elem -n game \
        -s "/gameList/game[last()]" -t elem -n path -v "./Stremio.flatpak" \
        -s "/gameList/game[last()]" -t elem -n name -v "Stremio" \
        -s "/gameList/game[last()]" -t elem -n image -v "./images/Stremio.png" \
        -s "/gameList/game[last()]" -t elem -n hidden -v "true" \
        -s "/gameList/game[last()]" -t elem -n lang -v "en" \
        "$FLATPAK_GAMELIST"
}

create_launcher() {
    echo "Creating launcher for Stremio..."
    mkdir -p "$PORTS_DIR"
    cat << EOF > "$LAUNCHER"
#!/bin/bash
export QTWEBENGINE_DISABLE_SANDBOX=1
if [ -z "\$XDG_RUNTIME_DIR" ] && [ -S /var/run/pulse/native ]; then
    export XDG_RUNTIME_DIR=/var/run
fi
export DISPLAY="\${DISPLAY:-:0.0}"
"$FLATPAK" run $APP_ID > /userdata/system/logs/${APPNAME,,}.log 2>&1
EOF
    chmod +x "$LAUNCHER"
}

add_stremio_to_ports_gamelist() {
    echo "Adding Stremio entry to ports gamelist.xml..."
    mkdir -p "$(dirname "$PORTS_IMAGE_PATH")"
    curl -fsSL "$LOGO_URL" -o "$PORTS_IMAGE_PATH"
    [ -f "$PORTS_GAMELIST" ] || echo "<gameList />" > "$PORTS_GAMELIST"
    xmlstarlet ed --inplace \
        -d "/gameList/game[path='./${APPNAME,,}.sh']" \
        -s "/gameList" -t elem -n game \
        -s "/gameList/game[last()]" -t elem -n path -v "./${APPNAME,,}.sh" \
        -s "/gameList/game[last()]" -t elem -n name -v "$APPNAME" \
        -s "/gameList/game[last()]" -t elem -n desc -v "Stremio" \
        -s "/gameList/game[last()]" -t elem -n image -v "./images/${APPNAME,,}.png" \
        -s "/gameList/game[last()]" -t elem -n rating -v "0" \
        -s "/gameList/game[last()]" -t elem -n releasedate -v "19700101T010000" \
        -s "/gameList/game[last()]" -t elem -n hidden -v "false" \
        "$PORTS_GAMELIST"
}

install_stremio
update_flatpak_gamelist
create_launcher
add_stremio_to_ports_gamelist

echo "Downloading key mapping file..."
curl -fL -o "$KEYS_PATH" "$KEYS_URL"

curl -s http://127.0.0.1:1234/reloadgames > /dev/null

echo "Stremio setup completed successfully."
dialog --msgbox "Installation complete!\n\nPlease head to Stremio settings and enable the Close Stremio when window is closed option" 10 60
