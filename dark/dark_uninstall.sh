#!/bin/bash
# Uninstaller for Dark Mode, installed by dark.sh.
# Turns dark mode off (the service's stop takes the dark theme out of the
# file manager's launcher), then removes the service and the theme files.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Dark Mode..."

    bua_remove_service dark_mode
    rm -rf /userdata/system/add-ons/darkmode

    echo "Dark Mode uninstalled."
}

main "$@"
