#!/usr/bin/env bash
# Uninstaller for the Amazon Luna App add-on: runs the add-on's own
# uninstaller, which removes only what it installed (the luna system and its
# game list, the luna service, its F1 shortcuts and theme pictures). It asks
# (on BUA's screen) whether to keep Launch Single Game for other systems, and
# what to keep for a later reinstall (sign-ins, profiles, settings).
#
# With --ignore-warning (BUA's "bua uninstall --ignore-warning", LB+RB in the
# BUA app) it asks nothing and removes everything (the uninstaller's --all).
# When a child's or teen's profile is set up, removing it needs the adult
# PIN: the uninstaller then says how, and removes nothing.

UNINSTALLER="/userdata/system/add-ons/luna/uninstall.sh"

args=()
for arg in "$@"; do
    [ "$arg" = "--ignore-warning" ] && args+=(--all)
done

if [ ! -f "$UNINSTALLER" ]; then
    echo "Amazon Luna App isn't installed (no $UNINSTALLER). Nothing to remove."
    exit 0
fi
bash "$UNINSTALLER" "${args[@]}"
