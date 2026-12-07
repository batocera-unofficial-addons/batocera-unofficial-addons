#!/bin/bash
# Uninstaller for xbased, installed by xbased.sh. Your xbased settings, saves
# and states (/userdata/system/configs/xbased) and your games are kept.
#   --ask    ask first, and whether to delete settings and saves too
#   --purge  also delete settings and saves

install_dir="/userdata/system/add-ons/xbased"
data_dir="/userdata/system/configs/xbased"
es_config_dir="/userdata/system/configs/emulationstation"
es_systems="$es_config_dir/es_systems_xbox.cfg"
es_state="$install_dir/es_systems_xbox.state"

ask=0; purge=0
for a in "$@"; do
    case "$a" in --ask) ask=1 ;; --purge) purge=1 ;; esac
done

if [ $ask = 1 ]; then
    echo "This removes xbased, its F1 menu entries and the xbased emulator"
    echo "for Xbox games. Your games in /userdata/roms/xbox are not touched."
    echo ""
    read -r -p "Uninstall xbased? [y/N] " ans
    case "$ans" in y|Y|yes|YES) ;; *) echo "Cancelled."; sleep 2; exit 0 ;; esac
    read -r -p "Also delete xbased's settings, saves and states? [y/N] " ans
    case "$ans" in y|Y|yes|YES) purge=1 ;; esac
fi

echo "========================================="
echo "Uninstalling: xbased"
echo "========================================="
echo ""

# Stop a running game. xbased runs from the AppImage's mount, its processes
# rename themselves ("window"), and it ignores SIGTERM, so find every process
# whose program is the AppImage's usr/bin/xbased and kill it the way
# Batocera's hotkey exit does (kill -9).
pkill -f "$install_dir/xbased.AppImage" 2>/dev/null
for exe in /proc/[0-9]*/exe; do
    case "$(readlink "$exe" 2>/dev/null)" in
        */usr/bin/xbased|*"/usr/bin/xbased (deleted)") p=${exe#/proc/}; kill -9 "${p%/exe}" 2>/dev/null ;;
    esac
done

# xbox system: take xbased (and .chd, which only it plays) out, and remove the
# file if this add-on created it and nothing else has been added to it
if [ -f "$es_systems" ]; then
    echo "Removing xbased from es_systems_xbox.cfg"
    python3 - "$es_systems" "$es_state" <<'PY'
import json, os, sys, xml.etree.ElementTree as ET
target, state_file = sys.argv[1:3]
try:
    with open(state_file) as f:
        state = json.load(f)
except (OSError, ValueError):
    state = {}
stock = set()
try:
    for s in ET.parse('/usr/share/emulationstation/es_systems.cfg').getroot().iter('system'):
        if s.findtext('name') == 'xbox':
            stock = {e.get('name') for e in s.iter('emulator')}
except (OSError, ET.ParseError):
    pass
tree = ET.parse(target, ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
root = tree.getroot()
for system in root.iter('system'):
    if system.findtext('name') != 'xbox':
        continue
    emulators = system.find('emulators')
    if emulators is not None:
        for emu in list(emulators.findall('emulator')):
            if emu.get('name') == 'xbased':
                emulators.remove(emu)
                continue
            for core in emu.iter('core'):
                bad = [b for b in (core.get('incompatible_extensions') or '').split() if b != '.chd']
                if bad:
                    core.set('incompatible_extensions', ' '.join(bad))
                else:
                    core.attrib.pop('incompatible_extensions', None)
    ext = system.find('extension')
    if ext is not None:
        if state.get('extension'):
            system.remove(ext)
        else:
            ext.text = ' '.join(e for e in (ext.text or '').split() if e != '.chd')
    others = {e.get('name') for e in system.iter('emulator')} - stock
    if state.get('created') and not others and system.find('extension') is None \
            and len(root.findall('system')) == 1:
        os.remove(target)
        sys.exit(0)
tree.write(target, encoding='UTF-8', xml_declaration=True)
PY
fi
rm -f "$es_config_dir/es_features_xbased.cfg"

# batocera-launch emulator, under any Python version's folder
rm -rf /userdata/system/.local/lib/python3*/site-packages/batocera_launch_xbased \
       /userdata/system/.local/lib/python3*/site-packages/batocera_launch_xbased-*.dist-info

# Games set to xbased go back to Batocera's default emulator. xbased's own
# options (xbox.xbased_*, per system or game) are settings, kept like saves
# unless --purge.
if [ -f /userdata/system/batocera.conf ]; then
    sed -i -E '/^xbox(\["[^"]*"\])?\.(emulator|core)=xbased$/d' /userdata/system/batocera.conf
    [ $purge = 1 ] && sed -i -E '/^xbox(\["[^"]*"\])?\.xbased_[a-z]+=/d' /userdata/system/batocera.conf
fi

# Desktop entries and their boot-time restore
rm -f /usr/share/applications/xbased.desktop /usr/share/applications/xbased-uninstall.desktop \
      "$data_dir/xbased.desktop" "$data_dir/xbased-uninstall.desktop"
restore_script="$data_dir/restore_desktop_entry.sh"
if [ -f "$restore_script" ]; then
    # Written back in place, not with sed -i: custom.sh may be a link to custom_service
    [ -f /userdata/system/custom.sh ] && { sed "\|$restore_script|d" /userdata/system/custom.sh > /userdata/system/custom.sh.tmp && cat /userdata/system/custom.sh.tmp > /userdata/system/custom.sh; rm -f /userdata/system/custom.sh.tmp; }
    rm -f "$restore_script"
fi

if [ -d "$install_dir" ]; then
    echo "Removing $install_dir"
    rm -rf "${install_dir:?}"
fi
if [ $purge = 1 ] && [ -d "$data_dir" ]; then
    echo "Removing $data_dir"
    rm -rf "${data_dir:?}"
fi

echo ""
echo "========================================="
echo "Uninstallation complete: xbased"
[ $purge = 1 ] || echo "Your settings and saves in $data_dir are kept."
echo "========================================="

[ $ask = 1 ] && sleep 3
killall -9 emulationstation 2>/dev/null
exit 0
