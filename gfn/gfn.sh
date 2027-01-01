#!/bin/bash
# GeForce NOW: NVIDIA's GeForce NOW as its own controller-friendly app, with
# its own system in EmulationStation (your library or free-to-play games as
# a game list, 3D boxes, launch a game straight from the list).
# Project: https://github.com/rmach89/gfn-bato-hipp
#
# This runs the project's own installer from its main branch. Its questions
# (Launch Single Game...) show on BUA's screen through BUA's dialog. The
# add-on also keeps itself up to date (GeForce NOW Settings > Updates).
# 64-bit PCs and 64-bit ARM.

REPO="rmach89/gfn-bato-hipp"
INSTALLER_URL="https://raw.githubusercontent.com/$REPO/main/install.sh"
TMP="/tmp/gfn-install.sh"

case "$(uname -m)" in
    x86_64|amd64|aarch64|arm64) ;;
    *)
        dialog --title "GeForce NOW" --msgbox "Unsupported architecture: $(uname -m). GeForce NOW runs on 64-bit PCs and 64-bit ARM." 8 60
        exit 1 ;;
esac

echo "Downloading the GeForce NOW installer..."
if ! curl -fsSL "$INSTALLER_URL" -o "$TMP"; then
    dialog --title "GeForce NOW" --msgbox "Couldn't download the installer from GitHub. Check the internet connection and try again." 8 60
    exit 1
fi

# GFN_FROM_BUA: BUA removes it (its Uninstall), so the add-on makes no
# Uninstaller shortcut of its own, and its own updates keep it that way
GFN_FROM_BUA=1 bash "$TMP"
rc=$?
rm -f "$TMP"
if [ $rc -ne 0 ] || [ ! -f /userdata/system/add-ons/gfn/uninstall.sh ]; then
    echo "GeForce NOW didn't install (see /userdata/system/logs/gfn-install.log)."
    exit 1
fi

echo "GeForce NOW is installed: it's in the carousel as its own system, and in F1 > Applications (GeForce NOW and GeForce NOW Settings). Uninstall it from BUA."
