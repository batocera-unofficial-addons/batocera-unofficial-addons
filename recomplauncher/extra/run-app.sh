#!/bin/bash
# Starts one recomp installed in RecompLauncher, from its launcher in the
# Recomp system or in its console's. RecompLauncher starts it the way it does
# from its own shortcuts (setup, saves, mods and options the player chose).
#
# Usage: run-app.sh <recomp id>

. /userdata/system/add-ons/recomplauncher/env.sh
echo "$(date): Starting recomp $1"
[ -n "$1" ] || { echo "No recomp id given."; exit 1; }

# stop-app.sh (Hotkey + Start) ends this process group, then every process
# carrying this run's tag
pgid_file="/tmp/recomp-app.pgid"
tag_file="/tmp/recomp-app.tag"

# Every process the recomp starts inherits this tag. Proton and Wine start the
# game outside the process group below, so the tag is how stop-app.sh finds
# them, and how this script knows the game is really gone.
tag="recomp-$$-$(date +%s)"
tagged() {
    grep -qlxz "RECOMP_APP_RUN=$tag" /proc/[0-9]*/environ 2>/dev/null
}

echo "$tag" > "$tag_file"
RECOMP_APP_RUN="$tag" setsid "$app_image" --play "$1" &
pid=$!
echo "$pid" > "$pgid_file"
wait "$pid"
status=$?
# Back to EmulationStation only once the game has closed
while tagged; do
    sleep 1
done
rm -f "$pgid_file" "$tag_file"
echo "Recomp $1 exited ($status)."
exit "$status"
