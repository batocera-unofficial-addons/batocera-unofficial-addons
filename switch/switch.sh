#!/bin/bash
# Switch (Eden and Ryujinx). The add-on lives in the SBUA
# (KevoBato/sbua on GitHub, folder switch): this runs its installer, which also
# replaces the previous Switch pack that earlier versions installed.

# BUA's updater runs this with BUA_REGISTRATION_ONLY=1 to check for updates:
# the SBUA installer then only reports the latest Eden and Ryujinx builds
# (bua_register), and installs nothing.

# Team Pixel Nostalgia's RGS build comes with Switch of its own
if [ -f "/userdata/system/rgs.version" ]; then
    [ -n "${BUA_REGISTRATION_ONLY:-}" ] && exit 0
    msg="Team Pixn comes with Switch. This add-on isn't needed and was not installed."
    echo "$msg"
    { dialog --title "Switch" --msgbox "$msg" 7 60 </dev/tty >/dev/tty && clear >/dev/tty; } 2>/dev/null
    exit 0
fi

curl -fsSL https://github.com/KevoBato/sbua/raw/refs/heads/main/switch/switch.sh | bash
