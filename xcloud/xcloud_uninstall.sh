#!/bin/bash
# Removes Xbox Cloud Gaming with the add-on's own uninstaller
# (/userdata/system/add-ons/xcloud/uninstall.sh), which knows what it put
# where: its EmulationStation system and game list, the F1 shortcuts, its
# boot service and Launch Single Game. It asks on BUA's screen what to keep
# (sign-ins, profiles and settings) for a later reinstall; with
# --ignore-warning (LB+RB in the BUA app) it removes everything without
# asking. When a child's or teen's profile is set up, it needs the adult
# PIN, and says to use the app's own uninstaller from a terminal.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"
bua_uninstall_args "$@"

UNINSTALLER=/userdata/system/add-ons/xcloud/uninstall.sh
if [ ! -f "$UNINSTALLER" ]; then
    echo "Xbox Cloud Gaming isn't installed."
    exit 0
fi

bua_stop "/userdata/system/add-ons/xcloud/"
if [ "${BUA_IGNORE_WARNING}" = "true" ]; then
    bash "$UNINSTALLER" --all
else
    bash "$UNINSTALLER"
fi
rc=$?
bua_reload_games
exit $rc
