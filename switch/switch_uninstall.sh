#!/bin/bash
# Uninstaller for Switch (Eden and Ryujinx). The add-on lives in the SBUA
# (github.com/KevoBato/sbua, switch/): this runs its uninstaller, which also
# removes the previous Switch pack that earlier versions installed, keeping
# your keys, firmware, saves and settings unless you say Yes when asked
# (--ignore-warning answers Yes).

uninstaller="$(curl -fsSL https://github.com/KevoBato/sbua/raw/refs/heads/main/switch/switch_uninstall.sh)" \
    || { echo "Could not download the Switch uninstaller; nothing was removed."; exit 1; }
bash -c "${uninstaller}" switch_uninstall.sh "$@"
