#!/bin/bash
# Uninstaller for KytyPS5, installed by kytyps5.sh.
# Removes the emulator and its generator (or batocera-launch emulator on
# Batocera 44+), the PS5 system from EmulationStation, the F1 > Applications
# entry,
# the ps5 settings the installer added to batocera.conf, and the log.
# Games in /userdata/roms/ps5 are kept. The BUA Python hook is shared with
# other add-ons, so it stays.

APP_NAME="KytyPS5"

install_dir="/userdata/system/add-ons/kytyps5"
es_systems="/userdata/system/configs/emulationstation/es_systems_ps5.cfg"
batocera_conf="/userdata/system/batocera.conf"
log_file="/userdata/system/logs/kyty.log"
restore_script="/userdata/system/configs/kytyps5/restore_desktop_entry.sh"

echo "Removing ${APP_NAME}..."

pkill -f "${install_dir}/kyty_emulator" >/dev/null 2>&1
pkill -f "${install_dir}/kyty_launcher" >/dev/null 2>&1

rm -rf "${install_dir:?}"
rm -f "${es_systems}" "${log_file}" /userdata/system/logs/kyty-launcher.log

# The PS5 system's logo
rm -f /userdata/roms/ps5/theme.xml /userdata/roms/ps5/images/ps5-logo.svg /userdata/roms/ps5/images/ps5-logo-w.svg
rmdir /userdata/roms/ps5/images 2>/dev/null

# F1 > Applications entry and its restore at boot
rm -f /usr/share/applications/KytyPS5.desktop
if [ -f /userdata/system/custom.sh ]; then
    # Written back in place, not with sed -i: custom.sh may be a link to custom_service
    sed "\|${restore_script}|d" /userdata/system/custom.sh > /userdata/system/custom.sh.tmp && cat /userdata/system/custom.sh.tmp > /userdata/system/custom.sh; rm -f /userdata/system/custom.sh.tmp
fi
rm -rf /userdata/system/configs/kytyps5

# Batocera 44+: the batocera-launch emulator, under any Python version's folder
rm -rf /userdata/system/.local/lib/python3*/site-packages/batocera_launch_kyty \
       /userdata/system/.local/lib/python3*/site-packages/batocera_launch_kyty-*.dist-info

if [ -f "${batocera_conf}" ]; then
    sed -i '/^ps5\.emulator=kyty$/d; /^ps5\.core=kyty$/d; /^ps5\.bezel=none$/d' "${batocera_conf}"
fi

echo "${APP_NAME} has been removed. Games in /userdata/roms/ps5 were kept."

killall -9 emulationstation
