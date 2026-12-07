#!/bin/bash
# Uninstaller for Tailscale, installed by tailscale.sh.
# Stops tailscaled, removes the tailscale service and programs and its log,
# and puts back the /etc/sysctl.conf the service replaced (the service
# keeps the one it found as sysctl.conf.bak). /dev/net/tun is left: other
# VPNs and containers use it too.
# Tailscale's login for this device (its state file) is kept unless you say
# Yes when asked; with --ignore-warning it is deleted without asking.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/tailscale"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Tailscale..."

    # The service script does nothing on stop, so stop tailscaled here
    bua_remove_service tailscale
    bua_stop "${APP_DIR}/"
    if [ -f /etc/sysctl.conf.bak ]; then
        mv -f /etc/sysctl.conf.bak /etc/sysctl.conf
    fi

    # Everything but the login: the programs, the log and the caches
    # tailscaled writes next to its state file
    if [ -d "${APP_DIR}" ]; then
        find "${APP_DIR}" -mindepth 1 -maxdepth 1 ! -name state -exec rm -rf {} +
    fi

    if [ -e "${APP_DIR}/state" ] && bua_ask "Tailscale" \
        "Also delete Tailscale's login for this device?\n\n${APP_DIR}"; then
        rm -f "${APP_DIR}/state"
    fi
    bua_remove_empty_dirs "${APP_DIR}"

    echo "Tailscale uninstalled."
    bua_kept "Tailscale login details" "${APP_DIR}"
    echo "To take this device off your tailnet, remove it in the Tailscale admin console."
}

main "$@"
