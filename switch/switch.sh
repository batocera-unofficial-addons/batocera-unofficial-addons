#!/bin/bash
# Switch (Eden and Ryujinx). The add-on lives in the SBUA
# (KevoBato/sbua on GitHub, folder switch): this runs its installer, which also
# replaces the previous Switch pack that earlier versions installed.

# Check if rgs.version exists
if [ -f "/userdata/system/rgs.version" ]; then
    dialog --msgbox "Team Pixel Nostalgia's build supports Switch emulation natively. No need to install it via BUA." 8 60
    clear
    exit 0
fi

curl -fsSL https://github.com/KevoBato/sbua/raw/refs/heads/main/switch/switch.sh | bash
