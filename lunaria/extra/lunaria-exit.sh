#!/bin/bash
# Quits Lunaria for Hotkey+Start (run by evmapy, see android.keys).
# Asks it to close first, then forces it, so a game that has hung still
# returns to EmulationStation. Matches the path, because games can rename
# the process (Unity shows as __MONO__).
pattern="/userdata/system/add-ons/lunaria/lunari[a]( |$)"
# The iOS system daemons a game started, which run as "lunaria --ios-xpc-service"
daemons="^lunaria [-]-ios-xpc-service"
if pkill -f "$pattern"; then
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        sleep 0.3
        pgrep -f "$pattern" >/dev/null || break
    done
    pkill -9 -f "$pattern"
fi
pkill -9 -f "$daemons"
exit 0
