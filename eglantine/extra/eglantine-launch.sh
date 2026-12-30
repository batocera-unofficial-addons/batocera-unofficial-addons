#!/bin/bash
# Launch wrapper for the Switch 2 emulators (Eglantine, Lichii), the
# command their generators (or batocera-launch emulators on Batocera 44+) give,
# after writing the emulator's settings, controllers and folders
# (eglantine_config.py):
#   eglantine-launch.sh <eglantine|lichii> [game]
# A game is a dump folder named <Game>.sw2, or a .nup or .nx file (opened as
# it is; Eglantine has no .nx loader, so eglantine_config.py picks Lichii for
# those). With no game, it opens that emulator's own window, for keys,
# firmware, controllers and settings (F1 > Applications).

install_dir="/userdata/system/add-ons/eglantine"
log_file="/userdata/system/logs/eglantine.log"

emulator="eglantine"
case "$1" in
    eglantine|lichii) emulator="$1"; shift ;;
esac

# The last argument is the game; with no arguments ${@: -1} would be $0
target=""
[ $# -gt 0 ] && target="${@: -1}"

appimage="$install_dir/$emulator.AppImage"
if [ ! -x "$appimage" ]; then
    echo "[eglantine] $emulator is not installed ($appimage). Install the Switch 2 add-on again." > "$log_file"
    exit 1
fi

[ -n "$DISPLAY" ] || export DISPLAY=$(getLocalXDisplay)
unset WAYLAND_DISPLAY

# The emulator's own window
if [ -z "$target" ]; then
    exec "$appimage" > "$log_file" 2>&1
fi

# A Switch 2 dump is a folder (base/exefs/main, base/romfs, ...); the
# emulator wants its exefs/main file. A .nup or .nx file is opened as it is.
game="$target"
if [ -d "$target" ]; then
    game=""
    for candidate in base/exefs/main exefs/main; do
        if [ -f "$target/$candidate" ]; then
            game="$target/$candidate"
            break
        fi
    done
    [ -n "$game" ] || game=$(find "$target" -maxdepth 4 -type f -path "*/exefs/main" | sort | head -n1)
fi
if [ ! -f "$game" ]; then
    echo "Not a Switch 2 game (no exefs/main in it): $target" > "$log_file"
    exit 1
fi

echo "[eglantine] starting $emulator ($(cat "$install_dir/$emulator.version" 2>/dev/null))" > "$log_file"

total_mb=0
while read -r name value unit; do
    [ "$name" = "MemTotal:" ] && total_mb=$((value / 1024)) && break
done < /proc/meminfo

# Batocera has no swap, and Switch 2 games can need more memory than a 16 GB
# machine with built-in graphics has (Mario Kart World only reaches its title
# screen with it). Without other swap, add compressed swap in RAM (zram, half
# the RAM; game memory compresses about 5 to 1) for as long as the game runs.
zram_added=""
swap_total=$(awk '/^SwapTotal:/{print $2}' /proc/meminfo)
if [ "${swap_total:-0}" -eq 0 ] && { [ -e /sys/block/zram0 ] || modprobe zram 2>/dev/null; } \
    && [ "$(cat /sys/block/zram0/disksize 2>/dev/null)" = "0" ] \
    && echo "$((total_mb / 2))M" > /sys/block/zram0/disksize \
    && mkswap /dev/zram0 >/dev/null 2>&1 && swapon -p 100 /dev/zram0; then
    zram_added=1
    swappiness=$(cat /proc/sys/vm/swappiness)
    echo 100 > /proc/sys/vm/swappiness
    echo "[eglantine] added $((total_mb / 2)) MB of compressed swap (zram)" >> "$log_file"
fi

# Some games make the emulator use up all the RAM, which freezes the whole
# machine (no keyboard, no SSH) long before Linux steps in. Start it marked as
# the first thing to kill when memory runs out, and watch the free memory:
# below the limit, the emulator is killed and ES comes back.
# Loading can take over 2 GB a second, so it checks 4 times a second.
# EGLANTINE_MIN_FREE_MB=<MB> sets the limit (default 10% of RAM, at least 1.5 GB).
# setsid gives the AppImage and the emulator it starts their own process
# group, so the watchdog can kill them all whatever the emulator is called.
(echo 1000 > /proc/self/oom_score_adj; exec setsid "$appimage" -f -g "$game") >> "$log_file" 2>&1 &
pid=$!
renice -n -10 $$ >/dev/null 2>&1

# Stopped by Batocera (batocera-launch or ES ending the game): close the
# emulator too. In its own process group, it doesn't get the signal by itself
# and would keep running after ES comes back.
stop_emulator() {
    echo "[eglantine] stopped, closing the emulator" >> "$log_file"
    kill -TERM -- -"$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.25
    done
    kill -9 -- -"$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null
    if [ -n "$zram_added" ]; then
        swapoff /dev/zram0 && echo 1 > /sys/block/zram0/reset
        echo "$swappiness" > /proc/sys/vm/swappiness
    fi
    exit 143
}
trap stop_emulator TERM INT HUP

min_free_mb=${EGLANTINE_MIN_FREE_MB:-$((total_mb / 10))}
[ -n "$EGLANTINE_MIN_FREE_MB" ] || [ "$min_free_mb" -ge 1536 ] || min_free_mb=1536
echo "[eglantine] memory watchdog: ${total_mb} MB RAM, kills the emulator below ${min_free_mb} MB free" >> "$log_file"

while kill -0 "$pid" 2>/dev/null; do
    # Free swap (a swapfile or zram) counts too: the kernel can still move
    # memory there
    available_mb=""
    swap_free_mb=0
    while read -r name value unit; do
        case "$name" in
            MemAvailable:) available_mb=$((value / 1024)) ;;
            SwapFree:) swap_free_mb=$((value / 1024)); break ;;
        esac
    done < /proc/meminfo
    [ -n "$available_mb" ] && available_mb=$((available_mb + swap_free_mb))
    if [ -n "$available_mb" ] && [ "$available_mb" -lt "$min_free_mb" ]; then
        echo "[eglantine] only ${available_mb} MB of memory left, closing the emulator before the machine freezes" >> "$log_file"
        kill -9 -- -"$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null
        break
    fi
    sleep 0.25
done
wait "$pid"
status=$?

if [ -n "$zram_added" ]; then
    swapoff /dev/zram0 && echo 1 > /sys/block/zram0/reset
    echo "$swappiness" > /proc/sys/vm/swappiness
fi
exit $status
