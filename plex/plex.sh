#!/bin/bash

# Set the application name
APPNAME="Plex"

# Define paths
ADDONS_DIR="/userdata/system/add-ons"
PORTS_DIR="/userdata/roms/ports"
FLATPAK_GAMELIST="/userdata/roms/flatpak/gamelist.xml"
PORTS_GAMELIST="/userdata/roms/ports/gamelist.xml"
LOGO_URL="https://static1.howtogeekimages.com/wordpress/wp-content/uploads/2023/03/Plex-logo.jpg"
LAUNCHER="${PORTS_DIR}/${APPNAME,,}.sh"
PORTS_IMAGE_PATH="/userdata/roms/ports/images/${APPNAME,,}.png"
KEYS_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/netflix/extra/Netflix.sh.keys"
KEYS_PATH="/userdata/roms/ports/plex.sh.keys"

# Ensure xmlstarlet is installed
if ! command -v xmlstarlet &> /dev/null; then
    dialog --title "Plex" --msgbox "xmlstarlet is not installed. Please install xmlstarlet before running this script." 8 60
    exit 1
fi

# Progress bar function using percentage from log
show_progress_bar_from_log() {
    local LOGFILE=$1  # Log file to monitor
    local PROGRESS=0  # Initial progress

    while kill -0 "$2" 2>/dev/null; do
        if [ -f "$LOGFILE" ]; then
            # Extract the latest percentage from the log file
            PROGRESS=$(grep -oE '[0-9]+%' "$LOGFILE" | tail -n 1 | tr -d '%')
            if [ -z "$PROGRESS" ]; then
                PROGRESS=0
            fi
            printf "\r[%-50s] %d%%" "$(printf '#%.0s' $(seq 1 $((PROGRESS / 2))))" "$PROGRESS"
        fi
        sleep 0.5
    done

    printf "\r[%-50s] 100%%\n" "$(printf '#%.0s' $(seq 1 50))"
}

# Add Flathub repository and install Plex
install_plex() {
    echo "Adding Flathub repository..."
    flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo

    echo "Installing Plex..."
    local LOGFILE=/tmp/plex_install.log

    # Run flatpak install in the background and monitor with progress bar
    flatpak install --system -y flathub tv.plex.PlexHTPC &> "$LOGFILE" &
    show_progress_bar_from_log "$LOGFILE" $!

    echo "Updating Batocera Flatpaks..."
    batocera-flatpak-update &> /dev/null

    echo "Plex installation completed successfully."
}

# Overwrite the flatpak gamelist.xml with Plex entry
update_flatpak_gamelist() {
    echo "Updating flatpak gamelist.xml with Plex entry..."

    if [ ! -f "${FLATPAK_GAMELIST}" ]; then
        echo "<gameList />" > "${FLATPAK_GAMELIST}"
    fi

    xmlstarlet ed --inplace \
        -d "/gameList/game[path='./Plex.flatpak']" \
        -s "/gameList" -t elem -n game \
        -s "/gameList/game[last()]" -t elem -n path -v "./Plex.flatpak" \
        -s "/gameList/game[last()]" -t elem -n name -v "Plex" \
        -s "/gameList/game[last()]" -t elem -n image -v "./images/Plex.png" \
        -s "/gameList/game[last()]" -t elem -n rating -v "" \
        -s "/gameList/game[last()]" -t elem -n releasedate -v "" \
        -s "/gameList/game[last()]" -t elem -n hidden -v "true" \
        -s "/gameList/game[last()]" -t elem -n lang -v "en" \
        "${FLATPAK_GAMELIST}"

    echo "Flatpak gamelist.xml updated with Plex entry."
}

# Create launcher for Plex
create_launcher() {
    echo "Creating launcher for Plex..."
    mkdir -p "${PORTS_DIR}"
    cat << EOF > "${LAUNCHER}"
#!/bin/bash
flatpak run tv.plex.PlexHTPC --no-sandbox
EOF
    chmod +x "${LAUNCHER}"
    echo "Launcher created at ${LAUNCHER}."
}

# Add Plex entry to Ports gamelist.xml
add_plex_to_ports_gamelist() {
    echo "Adding Plex entry to ports gamelist.xml..."
    mkdir -p "$(dirname "${PORTS_IMAGE_PATH}")"
    curl -fsSL "${LOGO_URL}" -o "${PORTS_IMAGE_PATH}"

    if [ ! -f "${PORTS_GAMELIST}" ]; then
        echo "Ports gamelist.xml not found. Creating a new one."
        echo "<gameList />" > "${PORTS_GAMELIST}"
    fi

    # Skip the entry on an update, so it isn't listed twice
    [ -f "${PORTS_GAMELIST}" ] || printf '<?xml version="1.0"?>\n<gameList/>\n' > "${PORTS_GAMELIST}"
    if ! grep -qF "./${APPNAME,,}.sh<" "${PORTS_GAMELIST}"; then
        xmlstarlet ed --inplace \
            -s "/gameList" -t elem -n game \
            -s "/gameList/game[last()]" -t elem -n path -v "./${APPNAME,,}.sh" \
            -s "/gameList/game[last()]" -t elem -n name -v "${APPNAME}" \
            -s "/gameList/game[last()]" -t elem -n desc -v "Plex Media Player" \
            -s "/gameList/game[last()]" -t elem -n image -v "./images/${APPNAME,,}.png" \
            -s "/gameList/game[last()]" -t elem -n rating -v "0" \
            -s "/gameList/game[last()]" -t elem -n releasedate -v "19700101T010000" \
            -s "/gameList/game[last()]" -t elem -n hidden -v "false" \
            "${PORTS_GAMELIST}"
    fi
    echo "Plex entry added to ports gamelist.xml."
}

# Run all steps
install_plex
update_flatpak_gamelist
create_launcher
add_plex_to_ports_gamelist

# Download the key mapping file
echo "Downloading key mapping file..."
curl -L -o "$KEYS_PATH" "$KEYS_URL"

echo "Plex setup completed successfully."
