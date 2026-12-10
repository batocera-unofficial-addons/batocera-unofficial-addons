#!/bin/bash
# Xbox Cloud Gaming: Xbox Cloud Gaming (xbox.com/play) as its own
# controller-friendly app, with its own system in EmulationStation.
# Project: https://github.com/rmach89/xcloud-batocera-hippos
#
# This runs the project's own installer, which downloads its newest
# release. Its questions (Launch Single Game, a newer version...) show on
# BUA's screen through BUA's dialog. 64-bit PCs, 64-bit ARM and 32-bit ARM.

REPO="rmach89/xcloud-batocera-hippos"
INSTALLER_URL="https://raw.githubusercontent.com/$REPO/main/install.sh"
TMP="/tmp/xcloud-install.sh"

case "$(uname -m)" in
    x86_64|amd64|aarch64|arm64|armv7*|armv8l) ;;
    *)
        dialog --title "Xbox Cloud Gaming" --msgbox "Unsupported architecture: $(uname -m). Xbox Cloud Gaming runs on 64-bit PCs and ARM (64-bit or ARMv7)." 8 60
        exit 1 ;;
esac

# the release the installer is about to fetch, for BUA's Updater
release_tag=$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest" 2>/dev/null \
    | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("tag_name", ""))
except Exception: pass' 2>/dev/null)

echo "Downloading the Xbox Cloud Gaming installer..."
if ! curl -fsSL "$INSTALLER_URL" -o "$TMP"; then
    dialog --title "Xbox Cloud Gaming" --msgbox "Couldn't download the installer from GitHub. Check the internet connection and try again." 8 60
    exit 1
fi

# XCLOUD_VIA_BUA: installed from BUA, so BUA's Uninstall removes it and
# F1 > Applications gets no uninstaller of its own
XCLOUD_VIA_BUA=1 bash "$TMP"
rc=$?
rm -f "$TMP"
if [ $rc -ne 0 ] || [ ! -f /userdata/system/add-ons/xcloud/uninstall.sh ]; then
    echo "Xbox Cloud Gaming didn't install (see /userdata/system/logs/xcloud-install.log)."
    exit 1
fi

# Tell BUA's Updater which release was installed (only when BUA runs this
# installer with its updater package; otherwise bua_register isn't defined).
if [ -n "$release_tag" ] && declare -F bua_register >/dev/null 2>&1; then
    bua_register "$release_tag" "github_release" "${REPO%%/*}" "${REPO#*/}" "custom" "" "" "" "$release_tag"
fi

echo "Xbox Cloud Gaming is installed: it's in the carousel as its own system, and in F1 > Applications."
