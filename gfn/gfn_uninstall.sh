#!/bin/bash
# Removes GeForce NOW with the add-on's own uninstaller. It asks (on BUA's
# screen) whether to keep its engine, your NVIDIA sign-in and its settings
# for a later reinstall. With --ignore-warning (bua uninstall, LB + RB in
# BUA's app) it removes everything without asking. Answering No ends with
# an error, so BUA keeps GeForce NOW on its list.

UNINSTALLER=/userdata/system/add-ons/gfn/uninstall.sh
if [ ! -f "$UNINSTALLER" ]; then
    echo "GeForce NOW isn't installed."
    exit 0
fi
bash "$UNINSTALLER" "$@"
