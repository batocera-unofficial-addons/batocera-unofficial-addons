#!/bin/bash

# === CONFIG ===
REPO_BASE="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/wayvnc/extra"
SERVICE_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/wayvnc_headless/extra/wayvnc_headless"
ADDONS_DIR="/userdata/system/add-ons"
SERVICES_DIR="/userdata/system/services"
SERVICE_NAME="wayvnc_headless"
PORT="5900"

# === STEP 1: Check for sway ===
# The service starts its own headless sway session, so no display (or
# running Wayland session) is needed, only the sway compositor that
# Batocera's Wayland builds ship. X11 builds don't have it.
if ! command -v sway >/dev/null 2>&1; then
    X11_SOCK=$(ls /tmp/.X11-unix/X* 2>/dev/null | head -n1)
    if [ -n "$X11_SOCK" ] || command -v Xorg >/dev/null 2>&1; then
        if dialog --yesno "This Batocera build uses X11 and has no sway.\n\nWayVNC Headless needs sway (Wayland builds). Would you like to install x11vnc instead?" 10 60; then
            curl -s "https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/x11vnc/x11vnc.sh" | bash
        fi
    else
        dialog --msgbox "ERROR: sway was not found.\n\nWayVNC Headless needs a Batocera build that ships sway (Wayland)." 8 60
    fi
    exit 0
fi

# === STEP 2: Detect architecture ===
ARCH=$(uname -m)
case "$ARCH" in
    x86_64)
        TAR_URL="$REPO_BASE/wayvnc_x86_64.tar.gz"
        ;;
    aarch64)
        TAR_URL="$REPO_BASE/wayvnc.tar.gz"
        ;;
    *)
        dialog --title "WayVNC" --msgbox "Unsupported architecture: $ARCH" 8 60
        exit 1
        ;;
esac
echo "Architecture: $ARCH"

fail() {
    rm -rf "$TMP_DIR"
    dialog --title "WayVNC Headless" --msgbox "$1" 9 65
    exit 1
}

# === STEP 3: Create destination directories ===
echo "Creating addon and service directories..."
mkdir -p "$ADDONS_DIR" "$SERVICES_DIR" /userdata/system/logs
TMP_DIR="$ADDONS_DIR/.wayvnc-install"
rm -rf "$TMP_DIR"
mkdir -p "$TMP_DIR"

# === STEP 4: Download WayVNC and the service script ===
echo "Downloading WayVNC..."
curl -fL "$TAR_URL" -o "$TMP_DIR/wayvnc.tar.gz" || fail "Failed to download WayVNC."
curl -fL "$SERVICE_URL" -o "$TMP_DIR/service" || fail "Failed to download the WayVNC service script."

# === STEP 5: Extract it and check that it runs here ===
# A Batocera update can drop a library it needs. Find out now, before an
# installed WayVNC is replaced, instead of in a service that never starts.
echo "Extracting WayVNC..."
tar -xzf "$TMP_DIR/wayvnc.tar.gz" -C "$TMP_DIR" || fail "Failed to extract WayVNC."
chmod +x "$TMP_DIR/wayvnc/bin/wayvnc" "$TMP_DIR/wayvnc/bin/wayvncctl" "$TMP_DIR/service"
if ! output=$(LD_LIBRARY_PATH="$TMP_DIR/wayvnc/lib" "$TMP_DIR/wayvnc/bin/wayvnc" --version 2>&1); then
    echo "$output"
    fail "WayVNC doesn't run on this version of Batocera, so it was not installed.\n\n$(echo "$output" | head -n 1)"
fi
echo "$output"

# === STEP 6: Stop the old service ===
# Older service scripts could wait forever in "start"
if [ -f "$SERVICES_DIR/$SERVICE_NAME" ]; then
    echo "Stopping the installed service..."
    batocera-services stop "$SERVICE_NAME" &>/dev/null
    pkill -f "$SERVICES_DIR/$SERVICE_NAME start"
fi

# === STEP 7: Move the new files into place ===
mkdir -p "$ADDONS_DIR/wayvnc"
rm -rf "$ADDONS_DIR/wayvnc/bin" "$ADDONS_DIR/wayvnc/lib"
mv "$TMP_DIR/wayvnc"/* "$ADDONS_DIR/wayvnc/" || fail "Failed to install WayVNC."
mv -f "$TMP_DIR/service" "$SERVICES_DIR/$SERVICE_NAME" || fail "Failed to install the WayVNC service."
rm -rf "$TMP_DIR"

# === STEP 8: Enable and start the service ===
batocera-services enable wayvnc_headless &
batocera-services start wayvnc_headless &>/dev/null &

# === STEP 9: Show completion message ===
dialog --msgbox "WayVNC headless add-on and service installed successfully!\n\nYou can connect via VNC on port $PORT." 8 55
