#!/bin/bash
# Hotkey + Start for an app started by run-app.sh: ends it and whatever it
# started. Quiver is asked first (SIGTERM, so it can back up the app's saves),
# then the app's other processes, then anything left is killed.

pgid_file="/tmp/quiver-app.pgid"
tag_file="/tmp/quiver-app.tag"
pgid=$(cat "$pgid_file" 2>/dev/null)
tag=$(cat "$tag_file" 2>/dev/null)
[[ "$pgid" =~ ^[0-9]+$ ]] || pgid=""
[[ "$tag" =~ ^quiver-[0-9-]+$ ]] || tag=""
[ -n "$pgid$tag" ] || exit 0

# Processes carrying the run's tag (QUIVER_APP_RUN, set by run-app.sh): with
# Proton or Wine the game runs outside Quiver's process group
tagged_pids() {
    [ -n "$tag" ] || return 0
    grep -lxz "QUIVER_APP_RUN=$tag" /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3
}

group_alive() {
    [ -n "$pgid" ] && kill -0 -- "-$pgid" 2>/dev/null
}

# Quiver first: it hands the app's saves off to its cloud backup. Up to 3 s.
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
