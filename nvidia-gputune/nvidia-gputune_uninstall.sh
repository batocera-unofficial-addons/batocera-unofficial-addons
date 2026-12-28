#!/bin/bash
# nvidia-gputune uninstall script 

set -eu

CONF_FILE="/userdata/system/batocera.conf"
SCRIPT_BIN="/userdata/system/add-ons/nv-gputune.py"
SERVICE_NAME="nv_gputune"
SERVICE_BIN="/userdata/system/services/${SERVICE_NAME}"
LINK_BIN="/usr/bin/nv-gputune"

batocera-services stop "$SERVICE_NAME" 2>/dev/null || true
batocera-services disable "$SERVICE_NAME" 2>/dev/null || true

rm -f "$SCRIPT_BIN" "$SERVICE_BIN" "$LINK_BIN" 2>/dev/null || true

#remove batocera.conf entries
[[ -f /userdata/system/batocera.conf ]] && \
    sed -i '/^#nv_gputune/d' /userdata/system/batocera.conf 2>/dev/null || true

echo "nvidia-gputune uninstalled."
