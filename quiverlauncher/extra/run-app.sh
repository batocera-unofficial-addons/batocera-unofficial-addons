#!/bin/bash
# Starts one app installed through Quiver Launcher 4, from its launcher in
# /userdata/roms/quiver. Quiver works out how to start it (the program, Wine,
# launch options and cloud saves the player chose in Quiver), the same way
# Quiver's own desktop shortcuts do: quiverlauncher.AppImage --launch <app id>.
#
# Usage: run-app.sh <app id>

export $(cat /proc/1/environ | tr '\0' '\n')
export DISPLAY=:0.0
# init's HOME is /, on Batocera's small RAM overlay (lost at reboot): Quiver's
# browser cache and the Wine prefix belong in /userdata, like ES's own HOME
export HOME=/userdata/system

app_dir="/userdata/system/add-ons/quiverlauncher"
app_image="${app_dir}/quiverlauncher.AppImage"
log_file="/userdata/system/logs/quiverlauncher.log"
# stop-app.sh (Hotkey + Start) ends this process group
pgid_file="/tmp/quiver-app.pgid"

# Quiver 4 keeps its library here (set the same way in Launcher)
export QUIVER_DATA="${app_dir}/data"
# Quiver runs Windows apps with `wine`; bin/wine finds Batocera's
export PATH="${app_dir}/bin:${PATH}"

mkdir -p "$(dirname "$log_file")"
exec &> >(tee -a "$log_file")
echo "$(date): Starting Quiver app $1"

if [ -z "$1" ]; then
    echo "No app id given."
    exit 1
fi
if [ ! -x "$app_image" ]; then
    echo "quiverlauncher.AppImage not found or not executable."
    exit 1
fi

cd "$app_dir"
# Its own process group, so Hotkey + Start can end the app and everything it started
setsid "$app_image" --launch "$1" &
pid=$!
echo "$pid" > "$pgid_file"
wait "$pid"
status=$?
rm -f "$pgid_file"
echo "Quiver app $1 exited ($status)."
exit "$status"
