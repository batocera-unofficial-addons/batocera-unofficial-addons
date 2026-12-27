#!/bin/bash
# Hotkey + Start for a recomp started by run-app.sh: ends it and whatever it
# started. RecompLauncher is asked first (SIGTERM, so it can back up saves),
# then the app's other processes, then anything left is killed.

pgid_file="/tmp/recomp-app.pgid"
tag_file="/tmp/recomp-app.tag"
pgid=$(cat "$pgid_file" 2>/dev/null)
tag=$(cat "$tag_file" 2>/dev/null)
[[ "$pgid" =~ ^[0-9]+$ ]] || pgid=""
[[ "$tag" =~ ^recomp-[0-9-]+$ ]] || tag=""
[ -n "$pgid$tag" ] || exit 0

# Processes carrying the run's tag (RECOMP_APP_RUN, set by run-app.sh): with
# Proton or Wine the game runs outside RecompLauncher's process group. Not
# conmon: it keeps a Distrobox box running, which other programs may be using.
tagged_pids() {
    local p
    [ -n "$tag" ] || return 0
    for p in $(grep -lxz "RECOMP_APP_RUN=$tag" /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3); do
        [ "$(cat "/proc/$p/comm" 2>/dev/null)" = "conmon" ] || echo "$p"
    done
}

group_alive() {
    [ -n "$pgid" ] && kill -0 -- "-$pgid" 2>/dev/null
}

# RecompLauncher first, so it can finish what it writes. Up to 3 s.
if group_alive; then
    kill -TERM -- "-$pgid" 2>/dev/null
    for _ in 1 2 3 4 5 6; do
        group_alive || break
        sleep 0.5
    done
fi
# Then the rest of the app, up to 2 s, then whatever is left
pids=$(tagged_pids)
if [ -n "$pids" ]; then
    kill -TERM $pids 2>/dev/null
    for _ in 1 2 3 4; do
        [ -n "$(tagged_pids)" ] || break
        sleep 0.5
    done
fi
group_alive && kill -KILL -- "-$pgid" 2>/dev/null
pids=$(tagged_pids)
[ -n "$pids" ] && kill -KILL $pids 2>/dev/null
exit 0
