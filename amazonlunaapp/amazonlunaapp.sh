#!/usr/bin/env bash
# Amazon Luna App: Amazon Luna as its own app (Electron), from
# https://github.com/rmach89/luna-batocera-hippos (MIT). Unlike the "Amazon
# Luna" add-on (Luna in Google Chrome, in Ports), it needs no Chrome and is
# run with a controller from start to finish: its own "luna" system in the
# carousel, with your Luna games in its game list, an on-screen keyboard for
# signing in, its own Settings and updates (Settings > Updates).
# x86_64, aarch64 and armv7l; installs to /userdata/system/add-ons/luna.
# Logo: https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/amazonlunaapp/extra/amazonlunaapp-logo.png
#
# This runs the add-on's own installer, which downloads the newest version
# from its repository. Its question (Launch Single Game) appears on BUA's
# screen through BUA's dialog.

APPNAME="Amazon Luna App"
OWNER="rmach89"
REPO="luna-batocera-hippos"
INSTALLER_URL="https://raw.githubusercontent.com/rmach89/luna-batocera-hippos/main/install.sh"
PACKAGE_JSON="/userdata/system/add-ons/luna/app-source/package.json"

echo "Downloading the $APPNAME installer..."
installer="$(mktemp)" || exit 1
if ! curl -fsSL --retry 2 -o "$installer" "$INSTALLER_URL"; then
    rm -f "$installer"
    echo "Couldn't download the $APPNAME installer from GitHub. Nothing was installed."
    exit 1
fi
bash "$installer"
rc=$?
rm -f "$installer"
if [ "$rc" -ne 0 ]; then
    echo "$APPNAME didn't install (see above). The full log is /userdata/system/logs/luna-install.log."
    exit "$rc"
fi

# Tell BUA's Updater which release was installed (only when BUA runs this
# installer with its updater package; otherwise bua_register isn't defined).
# Each version is a release of the add-on's repository, tagged v<version>.
VERSION="$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$PACKAGE_JSON" 2>/dev/null | head -n1)"
if [ -n "$VERSION" ] && declare -F bua_register >/dev/null 2>&1; then
    bua_register "v$VERSION" "github_release" "$OWNER" "$REPO" "custom" "" "" "" "v$VERSION"
fi
exit 0
