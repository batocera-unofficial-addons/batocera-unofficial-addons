#!/bin/bash
# Hotkey + Start for an app started by run-app.sh: ends it and whatever it
# started. Quiver is asked first (SIGTERM, so it can back up the app's saves),
# then anything left is killed.

pgid_file="/tmp/quiver-app.pgid"
pgid=$(cat "$pgid_file" 2>/dev/null)
[[ "$pgid" =~ ^[0-9]+$ ]] || exit 0

kill -TERM -- "-$pgid" 2>/dev/null
for _ in 1 2 3 4 5 6; do
    kill -0 -- "-$pgid" 2>/dev/null || exit 0
    sleep 0.5
done
kill -KILL -- "-$pgid" 2>/dev/null
exit 0
