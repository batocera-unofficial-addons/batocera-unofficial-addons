# Shared by Launcher and run-app.sh (sourced, not run)

export $(tr '\0' '\n' < /proc/1/environ | grep -E '^[A-Za-z_]+=[^ ]*$')
export DISPLAY=:0.0
# init's HOME is /, on Batocera's small RAM overlay (lost at reboot). The
# library, saves and Wine prefix belong in /userdata, like ES's own HOME.
export HOME=/userdata/system

app_dir="/userdata/system/add-ons/recomplauncher"
app_image="${app_dir}/recomplauncher.AppImage"
log_file="/userdata/system/logs/recomplauncher.log"
# RecompLauncher runs Windows recomps with Proton, or `wine` when it finds
# none; tools/wine finds Batocera's
# (not bin/: BUA links that folder into /usr/bin for the whole system)
export PATH="${app_dir}/tools:${PATH}"

mkdir -p "${log_file%/*}"
# Start the log over once it is past 2 MB
[ "$(stat -c %s "$log_file" 2>/dev/null || echo 0)" -gt 2097152 ] && : > "$log_file"
exec &> >(tee -a "$log_file")
# Batocera's launcher leaves its own ends of its pipes open in here (above 0-2)
# and waits until every copy is closed. A Distrobox box started by a game would
# keep them open after the game, and EmulationStation wouldn't come back.
for fd in /proc/$$/fd/*; do
    fd="${fd##*/}"
    # 255 is bash's own, for the script it is reading
    [[ "$fd" =~ ^[0-9]+$ ]] && [ "$fd" -gt 2 ] && [ "$fd" -ne 255 ] && eval "exec ${fd}>&-"
done

if [ ! -x "$app_image" ]; then
    echo "recomplauncher.AppImage not found or not executable."
    exit 1
fi
cd "$app_dir" || exit 1
