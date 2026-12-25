#!/bin/bash
# Uninstaller for Lunaria, installed by lunaria.sh.
# Removes Lunaria and its generator (or batocera-launch emulator on
# Batocera 44+), the Android and iOS systems from EmulationStation, the F1 >
# Applications entry, the controller mappings, the android and ios settings
# the installer added to batocera.conf, and the log.
# Games in /userdata/roms/android and /userdata/roms/ios, and their data in
# /userdata/saves/android and /userdata/saves/ios, are kept. The BUA Python hook is shared with other add-ons, so it stays.
# BUA's Android entry used to be BlissOS (DRL Edition); when that is still
# installed, its own uninstaller removes it too.

APP_NAME="Lunaria"

install_dir="/userdata/system/add-ons/lunaria"
es_config_dir="/userdata/system/configs/emulationstation"
batocera_conf="/userdata/system/batocera.conf"
log_file="/userdata/system/logs/lunaria.log"
config_dir="/userdata/system/configs/lunaria"
restore_script="${config_dir}/restore_desktop_entry.sh"

echo "Removing ${APP_NAME}..."

# Games can rename the process (Unity shows as __MONO__), so match the path.
pkill -f "${install_dir}/lunari[a]( |$)" >/dev/null 2>&1

rm -rf "${install_dir:?}"
rm -f "${es_config_dir}/es_systems_android.cfg" "${es_config_dir}/es_systems_ios.cfg" "${log_file}" \
      /userdata/system/configs/evmapy/android.keys /userdata/system/configs/evmapy/ios.keys

# F1 > Applications entry and its restore at boot
rm -f /usr/share/applications/Lunaria.desktop
# custom.sh can be a link (Batocera 43+), so write it back in place: sed -i
# would replace the link with a copy
if [ -f /userdata/system/custom.sh ]; then
    sed "\|${restore_script}|d" /userdata/system/custom.sh > /userdata/system/custom.sh.tmp \
        && cat /userdata/system/custom.sh.tmp > /userdata/system/custom.sh
    rm -f /userdata/system/custom.sh.tmp
fi
rm -rf "${config_dir:?}"

# The "Lunaria Launcher" entry in the Android list
rm -f "/userdata/roms/android/Lunaria Launcher.lunaria" "/userdata/roms/android/Lunaria Launcher.lunaria.keys" \
      /userdata/roms/android/images/lunaria-launcher.png
if [ -f /userdata/roms/android/gamelist.xml ] && command -v xmlstarlet >/dev/null; then
    xmlstarlet ed -L -d "/gameList/game[path='./Lunaria Launcher.lunaria']" /userdata/roms/android/gamelist.xml
fi

# Batocera 44+: the batocera-launch emulator, under any Python version's folder
rm -rf /userdata/system/.local/lib/python3*/site-packages/batocera_launch_lunaria \
       /userdata/system/.local/lib/python3*/site-packages/batocera_launch_lunaria-*.dist-info

if [ -f "${batocera_conf}" ]; then
    sed -i -E '/^(android|ios)\.emulator=lunaria$/d; /^(android|ios)\.core=lunaria$/d; /^(android|ios)\.bezel=none$/d' "${batocera_conf}"
fi

echo "${APP_NAME} has been removed. Games in /userdata/roms/android and /userdata/roms/ios, and their data in /userdata/saves, were kept."

# BUA's Android entry used to install BlissOS (DRL Edition) as a Ports game.
# Lunaria replaced it, so uninstalling Android removes that one too, with its
# own uninstaller (it asks before removing AntiMicroX if something else uses
# it; --ignore-warning is passed on).
if [ -d /userdata/system/add-ons/android-bua ] || [ -e /userdata/system/configs/bat-drl/Android ]; then
    echo "Removing the old Android (BlissOS) add-on..."
    curl -Ls https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/Android/Install_Android_uninstall.sh \
        | bash -s -- "$@"
fi

killall -9 emulationstation
