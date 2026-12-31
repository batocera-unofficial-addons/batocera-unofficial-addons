#!/bin/bash
#=======================================================================
# Special thanks to Redemp/Rion and Spirit(RGS) for providing Gamescope
#=======================================================================

set -e

# This package replaces Batocera 42's own launcher files (Python 3.12
# configgen); on any other version games would stop launching
batocera_major=$(batocera-version 2>/dev/null | grep -o '^[0-9]*' || true)
if [ "$batocera_major" != "42" ]; then
    dialog --title "Gamescope" --msgbox "This Gamescope package is made for Batocera 42 only (this is ${batocera_major:-unknown}). Nothing was installed." 8 60
    exit 1
fi

GAMESCOPE_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/gamescope/extra/gamescope.tar.gz"
DEST_DIR="/userdata/system"
TAR_PATH="${DEST_DIR}/gamescope.tar.gz"
EXTRACT_DIR="${DEST_DIR}/gamescope"

echo "== Downloading gamescope.tar.gz =="
mkdir -p "$DEST_DIR"

if ! wget -q --show-progress -O "$TAR_PATH" "$GAMESCOPE_URL" || ! tar -tzf "$TAR_PATH" >/dev/null; then
    rm -f "${TAR_PATH:?}"
    dialog --title "Gamescope" --msgbox "Failed to download Gamescope." 8 60
    exit 1
fi

echo "== Removing old extracted directory =="
rm -rf "$EXTRACT_DIR"

echo "== Extracting archive =="
tar -xzf "$TAR_PATH" -C "$DEST_DIR"
rm -f "${TAR_PATH:?}"

INSTALL_SCRIPT="${EXTRACT_DIR}/install_gamescope_v42.sh"
UNINSTALL_SCRIPT="${EXTRACT_DIR}/uninstall_gamescope_v42.sh"

echo "== Setting executable permissions =="
chmod +x "$INSTALL_SCRIPT"
chmod +x "$UNINSTALL_SCRIPT"

echo "== Running installer =="
bash "$INSTALL_SCRIPT"

echo "== Gamescope v42 Installed Successfully =="
