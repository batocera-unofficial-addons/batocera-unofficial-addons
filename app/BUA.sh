#!/bin/bash
export DISPLAY=:0.0
URL="https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/bua_installerx86.py"
APP="$(mktemp)"

# The last try uses IPv4: on some home networks GitHub drops many IPv6
# connections.
for ip in "" "" -4; do
    curl -fsSL $ip --connect-timeout 10 --max-time 60 -o "$APP" "$URL" && [ -s "$APP" ] && break
    : > "$APP"
done

if [ ! -s "$APP" ]; then
    rm -f "${APP:?}"
    echo "Could not download BUA. Check your internet connection." >&2
    curl -s -X POST -d "Could not download BUA. Check your internet connection." http://127.0.0.1:1234/messagebox >/dev/null
    exit 1
fi

# Always run what was just downloaded; no copy is kept
exec 3< "$APP"
rm -f "${APP:?}"
python3 - <&3 3<&-
