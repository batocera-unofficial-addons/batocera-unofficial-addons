#!/bin/bash
# nvidia-gputune install script for Batocera 38+
# script needs batocera-services which was implemented in Batocera 38
set -eu

REPO="REPO="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/nvidia-gputune""

ADDON_DIR="/userdata/system/add-ons"
SERVICE_DIR="/userdata/system/services"

SCRIPT_NAME="nv-gputune.py"
SERVICE_NAME="nv_gputune"
UNINSTALL_NAME="nv-gputune_uninstall.sh"

SCRIPT_BIN="${ADDON_DIR}/${SCRIPT_NAME}"
UNINSTALL_BIN="${ADDON_DIR}/${UNINSTALL_NAME}"
SERVICE_BIN="${SERVICE_DIR}/${SERVICE_NAME}"

is_batocera() {
    [ -r /usr/share/batocera/batocera.version ] && [ -d /userdata/system ]
}

has_nvidia_gpu() {
    for gpu in /proc/driver/nvidia/gpus/*; do
        if [ -e "$gpu" ]; then
            return 0
        fi
    done
    return 1
}

configure_batocera_conf() {
    local bconf="/userdata/system/batocera.conf"
    [[ -f "$bconf" ]] || return 0

    sed -i '/^#nv_gputune/d' "$bconf"
    cat <<'EOF' >> "$bconf"
#nv_gputune.gpu=YOURMODEL #e.g. 1660
#nv_gputune.power=100
#nv_gputune.min_clock=300
#nv_gputune.max_clock=1860
#nv_gputune.offset=100
#nv_gputune.fan_curve=59:0,60:30,70:45,80:75,90:100
EOF
}

if ! is_batocera; then
    echo "This script requires Batocera." >&2
    exit 1
fi

# check if python3 and batocera-services exists
for cmd in python3 batocera-services; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Missing required command: $cmd" >&2
        exit 1
    fi
done

if ! has_nvidia_gpu; then
    echo "No NVIDIA card found." >&2
    exit 1
fi

mkdir -p "$ADDON_DIR" "$SERVICE_DIR"

curl -fsSL -o "$SCRIPT_BIN" "${REPO}/${SCRIPT_NAME}"
curl -fsSL -o "$UNINSTALL_BIN" "${REPO}/${UNINSTALL_NAME}"
curl -fsSL -o "$SERVICE_BIN" "${REPO}/${SERVICE_NAME}"

chmod +x "$SCRIPT_BIN" "$SERVICE_BIN" "$UNINSTALL_BIN"

# enable service
batocera-services enable "$SERVICE_NAME"
batocera-services restart "$SERVICE_NAME" 2>/dev/null || batocera-services start "$SERVICE_NAME" || true

# add some defaults to batocera.conf
configure_batocera_conf

echo "nvidia-gputune installed. Explore with nv-gputune command or check nv_gputune entries in batocera.conf."
