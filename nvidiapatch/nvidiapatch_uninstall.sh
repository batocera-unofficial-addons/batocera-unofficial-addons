#!/bin/bash
# Uninstaller for NVIDIA Patcher, installed by nvidiapatch.sh (patches.sh).
# Stops the nvidiapatch service, which puts back the original NVIDIA driver
# files it had replaced with patched ones, and removes the service, the
# patched copies the patcher keeps (in its own folder and in
# /userdata/system/add-ons/sunshine/nvidia) and its log.
# The patched driver files stay loaded until the next reboot.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling NVIDIA Patcher..."

    bua_remove_service nvidiapatch
    rm -rf /userdata/system/add-ons/nvidiapatch /userdata/system/add-ons/sunshine/nvidia
    # Sunshine's folder, if the patcher made it and Sunshine isn't installed
    bua_remove_empty_dirs /userdata/system/add-ons/sunshine
    rm -f /userdata/system/logs/nvidiapatch.log

    echo "NVIDIA Patcher uninstalled. Reboot to use the original NVIDIA driver files again."
}

main "$@"
