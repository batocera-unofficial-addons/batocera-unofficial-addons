#!/bin/bash
# Launch wrapper for Lunaria (Android and iOS games), called by the lunaria generator
# (or batocera-launch emulator on Batocera 44+) with the game's package: .apk,
# .xapk, .apks, .apkm, .aab or .ipa. With no game, or with the "Lunaria Launcher.lunaria"
# entry in the Android list, it opens Lunaria's own launcher (installed apps
# and settings), which is also what F1 > Applications does.

install_dir="/userdata/system/add-ons/lunaria"
config_dir="/userdata/system/configs/lunaria"
data_dir="/userdata/saves/android"
log_file="/userdata/system/logs/lunaria.log"

# Auto-detect the X display (it can be :0 or :1 depending on how X started)
[ -n "$DISPLAY" ] || export DISPLAY=:$(ls /tmp/.X11-unix | head -n1 | tr -dc 0-9).0

# The last argument is the game; with no arguments ${@: -1} would be $0.
# "Lunaria Launcher.lunaria" in the Android list opens the launcher too.
args=()
game=""
[ $# -gt 0 ] && game="${@: -1}"
# iOS games keep their data apart from Android games
case "$game" in
    *.ipa|*.IPA) data_dir="/userdata/saves/ios" ;;
esac

# Batocera runs games as root with umask 077, so everything Lunaria creates
# would be readable by root alone. iOS games run as the "mobile" user, and an
# app whose bundle that user cannot read has no main bundle and stops at
# start, so let others read (not write) what is made from here on, and open
# up what an earlier run already made.
umask 022
mkdir -p "$config_dir" "$data_dir"
case "$game" in
    *.ipa|*.IPA)
        chmod go+rX "$HOME/.cache" 2>/dev/null
        [ -d "$HOME/.cache/lunaria" ] && chmod -R go+rX "$HOME/.cache/lunaria" "$data_dir" 2>/dev/null
        # iOS games run offline: no host name resolves, as on a phone with no
        # connection. Old games' sign-in servers are gone, and some wait on them
        # forever (Angry Birds stays on LOADING). LUNARIA_IOS_OFFLINE=0 lets them
        # online.
        export LUNARIA_IOS_OFFLINE="${LUNARIA_IOS_OFFLINE:-1}"
        ;;
esac
[ -f "$config_dir/lunaria.conf" ] || cp "$install_dir/lunaria.conf.sample" "$config_dir/lunaria.conf" 2>/dev/null

# Full screen on the TV. Lunaria writes app data next to where it starts, so
# start in the saves folder.
export LUNARIA_FULLSCREEN=1
cd "$data_dir" || exit 1

# Settings and app data. These are what --config and --data-root set, but
# Lunaria only opens its launcher when run with no arguments at all, so pass
# them this way for both.
export LUNARIA_CONF="$config_dir/lunaria.conf"
export LUNARIA_DATA_ROOT="$data_dir"

# Games' language. With none set, Lunaria uses Japanese, so use Batocera's
# system language (en_US if unset), unless a language was picked in Lunaria's
# own menu (that is saved as LUNARIA_LOCALE in lunaria.conf).
if [ -z "$LUNARIA_LOCALE" ] && ! grep -q '^[[:space:]]*LUNARIA_LOCALE=' "$config_dir/lunaria.conf" 2>/dev/null; then
    lang=$(batocera-settings-get system.language 2>/dev/null)
    case "${lang:-en_US}" in
        ja*) LUNARIA_LOCALE=ja-JP ;;
        ko*) LUNARIA_LOCALE=ko-KR ;;
        zh_TW*|zh_HK*) LUNARIA_LOCALE=zh-TW ;;
        zh*) LUNARIA_LOCALE=zh-CN ;;
        de*) LUNARIA_LOCALE=de-DE ;;
        fr*) LUNARIA_LOCALE=fr-FR ;;
        es*) LUNARIA_LOCALE=es-ES ;;
        pt*) LUNARIA_LOCALE=pt-BR ;;
        *) LUNARIA_LOCALE=en-US ;;
    esac
    export LUNARIA_LOCALE
fi

case "$game" in
    ""|*.lunaria) ;;
    *) args+=("$game") ;;
esac

# Android games are played with the pointer (the left stick moves it), so it
# has to stay visible: Batocera's unclutter hides it whenever it stops, so
# pause unclutter while Lunaria runs.
# (Batocera 44's Wayland session has no unclutter.)
unclutter_cmd=""
unclutter_pid=$(pgrep -x unclutter | head -n1)
[ -n "$unclutter_pid" ] && unclutter_cmd=$(tr '\0' ' ' < "/proc/$unclutter_pid/cmdline" 2>/dev/null)
[ -n "$unclutter_cmd" ] && pkill -x unclutter

"$install_dir/lunaria" "${args[@]}" > "$log_file" 2>&1 &
lunaria_pid=$!
# A large pointer on Lunaria's window, so it can be seen from the couch
python3 "$install_dir/lunaria-cursor.py" "$lunaria_pid" >> "$log_file" 2>&1 &

# Hand Hotkey+Start's close (or a stop from batocera-launch) on to Lunaria
trap 'kill "$lunaria_pid" 2>/dev/null' TERM INT HUP
wait "$lunaria_pid"
status=$?
# wait returns early when a signal arrives, so wait for Lunaria to be gone
while kill -0 "$lunaria_pid" 2>/dev/null; do wait "$lunaria_pid"; status=$?; done
# An iOS game's system daemons go with it
pkill -9 -f "^lunaria [-]-ios-xpc-service" 2>/dev/null

# Bring unclutter back. It stays running, so it must not keep batocera-launch's
# output pipes open (batocera-launch waits for them to close before returning
# to EmulationStation): Popen closes every inherited file and detaches it.
if [ -n "$unclutter_cmd" ] && ! pgrep -x unclutter >/dev/null; then
    python3 -c 'import subprocess, sys
subprocess.Popen(sys.argv[1:], start_new_session=True, close_fds=True,
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)' $unclutter_cmd
fi
# Quitting with Hotkey+Start stops Lunaria with a signal; that is a normal exit
case $status in 130|137|143) status=0 ;; esac
exit $status
