#!/bin/bash
# Uninstaller for Conty, installed by conty.sh.
# Removes conty.sh and the /usr/bin/conty link to it.
# Keeps what Conty made in your home folder (~/.local/share/Conty, if
# there), and says where it is.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/conty"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Conty..."

    bua_stop "${APP_DIR}/"
    # Only the installer's link; never a conty that something else put there
    case "$(readlink /usr/bin/conty 2>/dev/null)" in
        "${APP_DIR}"/*) rm -f /usr/bin/conty ;;
    esac
    rm -rf "${APP_DIR:?}"

    echo "Conty uninstalled."
    bua_kept "Conty files" /userdata/system/.local/share/Conty
}

main "$@"
