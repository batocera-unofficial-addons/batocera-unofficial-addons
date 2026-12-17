#!/bin/bash
# Xenia Manager for Batocera: Xbox 360 DLC, title updates, patches, per-game
# settings (shared with EmulationStation), saves, gamer profiles and Xenia Netplay.
# Source: https://github.com/rmach89/xenia-manager-es (MIT)
#
# Runs Xenia Manager's own installer. It updates an existing install in place
# and keeps profiles and settings. Nothing in /usr is changed: a service links
# everything into place on /userdata.

repo="rmach89/xenia-manager-es"
branch="main"
installer_url="https://raw.githubusercontent.com/$repo/$branch/install.sh"
version_file="/userdata/system/xenia-manager/bua-version.json"

# The version on Xenia Manager's main branch. Prints nothing if GitHub can't be reached.
xm_latest_version() {
    curl -fsSL --max-time 20 "https://raw.githubusercontent.com/$repo/$branch/app/xenia_manager/__init__.py" \
        2>/dev/null | sed -n 's/^__version__ = "\(.*\)"$/\1/p'
}

# BUA's Updater: the installed version is read from bua-version.json, which
# every install writes (Xenia Manager's own updater runs the same installer),
# so updates made from inside Xenia Manager are seen too.
xm_bua_register() {
    declare -F bua_register >/dev/null 2>&1 || return 0
    bua_register "$1" "github_branch" "rmach89" "xenia-manager-es" "reinstall" \
        "json" "$version_file" "version" "xenia-manager-es:$branch"
}

# The BUA updater asks for the latest version this way; nothing is installed.
if [ "${BUA_REGISTRATION_ONLY:-0}" = "1" ]; then
    latest=$(xm_latest_version)
    [ -n "$latest" ] || { echo "Could not look up the latest Xenia Manager version." >&2; exit 1; }
    xm_bua_register "$latest"
    exit $?
fi

if [ "$(uname -m)" != "x86_64" ]; then
    echo "Xenia Manager needs x86_64 Batocera (Xenia only runs there)."
    exit 1
fi

work=$(mktemp -d 2>/dev/null || echo /tmp/xm-bua)
mkdir -p "$work"
trap 'rm -rf "$work"' EXIT
echo "Downloading the Xenia Manager installer..."
if ! curl -fsSL --retry 3 --connect-timeout 20 "$installer_url" -o "$work/install.sh"; then
    echo "Download failed. Check the internet connection and try again."
    exit 1
fi

# The installer reports the installed version to BUA itself (bua_register is passed on).
if ! bash "$work/install.sh"; then
    echo "Xenia Manager was not installed (details in /userdata/system/logs/xenia-manager-install.log)."
    exit 1
fi

echo
echo "Xenia Manager is in Ports. Update it from the add-ons' Updater or from Xenia Manager itself."
