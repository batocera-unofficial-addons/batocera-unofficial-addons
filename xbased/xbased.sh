#!/bin/bash
# Installer for xbased, an Original Xbox emulator offered as an alternative to
# xemu in the xbox system's emulator list (github.com/crazyriddler/xbased).
#
# xbased is a batocera-launch emulator on Batocera 44 and later (launch/) and a
# configgen generator on 43 and earlier (generator/). Games come from
# /userdata/roms/xbox; xbased also plays CHD images, which xemu doesn't, so
# .chd is added to the xbox system for xbased only. xbased keeps its settings,
# saves and states in /userdata/system/configs/xbased (XDG_DATA_HOME/xbased).

APPNAME="xbased"
install_dir="/userdata/system/add-ons/xbased"
data_dir="/userdata/system/configs/xbased"
roms_dir="/userdata/roms/xbox"
es_config_dir="/userdata/system/configs/emulationstation"
es_systems="$es_config_dir/es_systems_xbox.cfg"
es_features="$es_config_dir/es_features_xbased.cfg"
# What this add-on changed in es_systems_xbox.cfg (the uninstaller undoes it)
es_state="$install_dir/es_systems_xbox.state"
# Python's per-user site-packages, as seen by EmulationStation (HOME=/userdata/system)
user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())')
base_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/xbased"
bua_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/app"

fail() {
    dialog --title "$APPNAME" --msgbox "$1" 10 60
    exit 1
}

download() {   # url, destination; a failed download leaves no partial .tmp file
    wget -q --show-progress -O "$2.tmp" "$1" && mv -f "$2.tmp" "$2" && return 0
    rm -f "$2.tmp"
    return 1
}

[ "$(uname -m)" = x86_64 ] || fail "$APPNAME runs on x86_64 PCs only. This machine is $(uname -m)."

# Pick the launcher by Batocera version: 44 and later use batocera-launch,
# 43 and earlier use configgen's emulatorlauncher. -I keeps the per-user
# folders and the current directory out, so only the system's own packages count.
batocera_version=$(batocera-version 2>/dev/null)
major=$(echo "$batocera_version" | grep -o '^[0-9]*')
echo "Batocera version: ${batocera_version:-unknown}"
[ -n "$major" ] || fail "Could not read the Batocera version."
if [ "$major" -ge 44 ]; then
    launcher="batocera-launch"
    package="batocera_launch"
else
    launcher="emulatorlauncher"
    package="configgen.generators"
fi
python3 -I -c "import $package" 2>/dev/null \
    || fail "Batocera $major should have $launcher, but $package is missing. $APPNAME was not installed."
echo "Launcher: $launcher"

system_es_systems=/usr/share/emulationstation/es_systems.cfg
python3 - "$system_es_systems" <<'PY' || fail "This Batocera has no xbox system in $system_es_systems."
import sys, xml.etree.ElementTree as ET
sys.exit(0 if any(s.findtext('name') == 'xbox' for s in ET.parse(sys.argv[1]).getroot().iter('system')) else 1)
PY

# The standalone xbased (github.com/rmach89/Xbased-bato) uses the same folder
# but keeps its own links in place with a Batocera service at every boot, so
# take it out first. Its uninstaller keeps settings and saves.
if [ -f /userdata/system/services/xbased ]; then
    echo "Removing the standalone xbased first (settings and saves are kept)..."
    if [ -f "$install_dir/xbased_uninstall.sh" ]; then
        XBASED_NO_ES_RESTART=1 bash "$install_dir/xbased_uninstall.sh" -y
    fi
    if [ -f /userdata/system/services/xbased ]; then
        bash /userdata/system/services/xbased stop >/dev/null 2>&1
        rm -f /userdata/system/services/xbased
        batocera-services disable xbased >/dev/null 2>&1
    fi
fi

echo "Installing $APPNAME..."
mkdir -p "$install_dir/extra" "$data_dir" "$roms_dir" "$es_config_dir"

# Latest release
echo "Finding the latest $APPNAME release..."
url=$(curl -fsSL https://api.github.com/repos/crazyriddler/xbased/releases/latest \
    | grep '"browser_download_url"' | grep 'x86_64\.AppImage"' | head -1 | cut -d '"' -f 4)
[ -n "$url" ] || fail "Could not find the x86_64 AppImage in the latest $APPNAME release."

echo "Downloading $APPNAME..."
download "$url" "$install_dir/xbased.AppImage" || fail "Failed to download $APPNAME."
chmod +x "$install_dir/xbased.AppImage"

# Tell BUA's Updater which release was installed (only when BUA runs this
# installer with its updater package; otherwise bua_register isn't defined).
release_tag=$(echo "$url" | sed -n 's#.*/releases/download/\([^/]*\)/.*#\1#p')
if [ -n "$release_tag" ] && declare -F bua_register >/dev/null 2>&1; then
    bua_register "$release_tag" "github_release" "crazyriddler" "xbased" "custom" "" "" "" "$release_tag"
fi

# Launcher (F1 and EmulationStation): xbased's settings, saves and states in
# /userdata/system/configs/xbased, its game library in /userdata/roms/xbox.
# xbased can hand a running game to a new process of its own (loading a save
# state, a game restarting itself), so it waits until none is left, or
# EmulationStation would come back while the game still runs.
echo "Creating launcher..."
cat <<'LAUNCHER' > "$install_dir/launcher"
#!/bin/bash
export XDG_DATA_HOME=/userdata/system/configs
data_dir="$XDG_DATA_HOME/xbased"
mkdir -p "$data_dir"
grep -qxF "gamedir=/userdata/roms/xbox" "$data_dir/xbased.ini" 2>/dev/null \
    || echo "gamedir=/userdata/roms/xbox" >> "$data_dir/xbased.ini"
# AppImages need FUSE; without it, run by extracting to /tmp instead
if [ ! -e /dev/fuse ] || ! { command -v fusermount >/dev/null || command -v fusermount3 >/dev/null; }; then
    export APPIMAGE_EXTRACT_AND_RUN=1
fi
export SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1
# Controllers as EmulationStation and Batocera's other SDL emulators see them:
# with SDL's own Xbox/PlayStation drivers, a Bluetooth Xbox controller could
# be taken by SDL's Xbox driver and then be missing in xbased.
export SDL_JOYSTICK_HIDAPI=0
cd "$data_dir" || exit 1

/userdata/system/add-ons/xbased/xbased.AppImage "$@"
rc=$?

# By its program, not its name: xbased's processes rename themselves
# ("window" on Batocera 44), and the AppImage's mount may be gone already.
game_running() {
    local exe
    for exe in /proc/[0-9]*/exe; do
        case "$(readlink "$exe" 2>/dev/null)" in */usr/bin/xbased|*"/usr/bin/xbased (deleted)") return 0 ;; esac
    done
    return 1
}
sleep 1
while game_running; do sleep 1; done
exit $rc
LAUNCHER
chmod +x "$install_dir/launcher"

if [ "$launcher" = "batocera-launch" ]; then
    # A package plus the dist-info that registers it as the "xbased" emulator
    echo "Installing the batocera-launch emulator..."
    plugin_dir="$user_site/batocera_launch_xbased"
    dist_info="$user_site/batocera_launch_xbased-1.0.dist-info"
    mkdir -p "$plugin_dir" "$dist_info"
    download "$base_url/launch/batocera_launch_xbased/__init__.py" "$plugin_dir/__init__.py" \
        || fail "Failed to download the batocera-launch emulator."
    printf 'Metadata-Version: 2.1\nName: batocera-launch-xbased\nVersion: 1.0\n' > "$dist_info/METADATA"
    printf '[batocera_launch.emulators]\nxbased = batocera_launch_xbased:Xbased\n' > "$dist_info/entry_points.txt"
else
    # BUA's Python hook adds add-ons/*/generator to configgen's generators
    if [ ! -f "$user_site/usercustomize.py" ]; then
        echo "Installing BUA Python hook..."
        mkdir -p "$user_site"
        download "$bua_url/usercustomize.py" "$user_site/usercustomize.py" \
            || fail "Failed to download the BUA Python hook."
    fi
    echo "Installing the configgen generator..."
    gen_dir="$install_dir/generator/xbased"
    mkdir -p "$gen_dir"
    for f in __init__.py xbasedGenerator.py; do
        download "$base_url/generator/xbased/$f" "$gen_dir/$f" \
            || fail "Failed to download the configgen generator."
    done
fi

# xbox system: Batocera's emulators plus xbased, and .xiso/.chd added to the
# extensions (.chd for xbased only). If another add-on (or the user) already
# has an es_systems_xbox.cfg, xbased is added to that one, keeping its comments.
# The same script runs at every boot ("sync") to add extensions that
# Batocera's own xbox system has gained since (after a Batocera update), as
# the extension list here replaces Batocera's.
echo "Adding $APPNAME to the Xbox emulators..."
cat <<'PY' > "$install_dir/es_xbox.py"
import json, os, sys, xml.etree.ElementTree as ET
STOCK = '/usr/share/emulationstation/es_systems.cfg'
ADDED = ['.xiso', '.chd']

def parse(path):
    return ET.parse(path, ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))

def xbox(root):
    return next((s for s in root.iter('system') if s.findtext('name') == 'xbox'), None)

def merged(current, stock):
    exts = current.split()
    return ' '.join(exts + [e for e in stock.split() + ADDED if e not in exts])

def install(target, state_file):
    stock = xbox(ET.parse(STOCK).getroot())
    state = {}
    if os.path.exists(target):
        tree = parse(target)
    else:
        tree = ET.ElementTree(ET.Element('systemList'))
        state['created'] = True
    root = tree.getroot()
    system = xbox(root)
    if system is None:
        system = ET.SubElement(root, 'system')
        ET.SubElement(system, 'name').text = 'xbox'
    emulators = system.find('emulators')
    if emulators is None:
        emulators = ET.SubElement(system, 'emulators')
        for emu in stock.find('emulators'):
            emulators.append(emu)
    for emu in list(emulators.findall('emulator')):
        if emu.get('name') == 'xbased':
            emulators.remove(emu)
            continue
        for core in emu.iter('core'):
            bad = (core.get('incompatible_extensions') or '').split()
            if '.chd' not in bad:
                core.set('incompatible_extensions', ' '.join(bad + ['.chd']))
    xb = ET.SubElement(emulators, 'emulator', name='xbased')
    ET.SubElement(ET.SubElement(xb, 'cores'), 'core', default='false').text = 'xbased'
    ext = system.find('extension')
    if ext is None:
        ext = ET.Element('extension')
        ext.text = ''
        system.insert(1, ext)
        state['extension'] = True
    ext.text = merged(ext.text or '', stock.findtext('extension') or '.iso .squashfs')
    ET.indent(tree, space='  ')
    tree.write(target, encoding='UTF-8', xml_declaration=True)
    if not os.path.exists(state_file):     # a reinstall keeps what the first install found
        with open(state_file, 'w') as f:
            json.dump(state, f)

def sync(target):
    """Exit 2 when the file changed (EmulationStation must restart to see it)."""
    try:
        tree = parse(target)
        stock = xbox(ET.parse(STOCK).getroot())
    except (OSError, ET.ParseError):
        return 0
    system = xbox(tree.getroot())
    ext = system.find('extension') if system is not None else None
    if ext is None or stock is None:
        return 0
    new = merged(ext.text or '', stock.findtext('extension') or '')
    if new == (ext.text or '').strip():
        return 0
    ext.text = new
    tree.write(target, encoding='UTF-8', xml_declaration=True)
    return 2

if __name__ == '__main__':
    if sys.argv[1] == 'install':
        install(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'sync':
        sys.exit(sync(sys.argv[2]))
PY
python3 "$install_dir/es_xbox.py" install "$es_systems" "$es_state" \
    || fail "Failed to add $APPNAME to $es_systems."

# ES options for xbased (resolution, aspect ratio, upscaling...), saved in
# batocera.conf as xbox.xbased_<option> and passed to xbased as <option>=<value>
echo "Adding the ES options..."
download "$base_url/extra/es_features_xbased.cfg" "$es_features" || fail "Failed to download the ES options."

# Icon, from the AppImage (the repo's logo if that fails)
echo "Extracting icon..."
icon_tmp=$(mktemp -d)
( cd "$icon_tmp" && "$install_dir/xbased.AppImage" --appimage-extract usr/share/icons/hicolor/256x256/apps/xbased.png >/dev/null 2>&1 )
if [ -f "$icon_tmp/squashfs-root/usr/share/icons/hicolor/256x256/apps/xbased.png" ]; then
    cp -f "$icon_tmp/squashfs-root/usr/share/icons/hicolor/256x256/apps/xbased.png" "$install_dir/extra/icon.png"
else
    download "$base_url/extra/xbased-logo.png" "$install_dir/extra/icon.png"
fi
rm -rf "$icon_tmp"

# Desktop entry (F1 > Applications), kept on /userdata and put back at boot
echo "Creating desktop entry..."
persistent_desktop="$data_dir/xbased.desktop"
cat <<DESKTOP > "$persistent_desktop"
[Desktop Entry]
Version=1.0
Type=Application
Name=xbased
Exec=$install_dir/launcher
Icon=$install_dir/extra/icon.png
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
chmod +x "$persistent_desktop"
cp -f "$persistent_desktop" /usr/share/applications/xbased.desktop
chmod +x /usr/share/applications/xbased.desktop

# At boot (custom.sh, which runs after EmulationStation has started): the F1
# entry, and the xbox extensions synced with Batocera's (see es_xbox.py).
# ES only reads es_systems at start, so it restarts if they changed, which
# happens once after a Batocera update, and never while a game runs.
restore_script="$data_dir/restore_desktop_entry.sh"
cat <<RESTORE > "$restore_script"
#!/bin/bash
for name in xbased; do
    if [ ! -f "/usr/share/applications/\$name.desktop" ] && [ -f "$data_dir/\$name.desktop" ]; then
        cp "$data_dir/\$name.desktop" "/usr/share/applications/\$name.desktop"
        chmod +x "/usr/share/applications/\$name.desktop"
    fi
done
if [ -f "$install_dir/es_xbox.py" ]; then
    python3 "$install_dir/es_xbox.py" sync "$es_systems" >/dev/null 2>&1
    if [ \$? -eq 2 ] && ! pgrep -f "emulatorlauncher|batocera-launch" >/dev/null; then
        killall -9 emulationstation 2>/dev/null
    fi
fi
RESTORE
chmod +x "$restore_script"
touch /userdata/system/custom.sh
if ! grep -q "$restore_script" /userdata/system/custom.sh; then
    echo "bash \"$restore_script\" &" >> /userdata/system/custom.sh
fi
chmod +x /userdata/system/custom.sh

echo ""
echo "$APPNAME is installed."
echo "Choose it for Xbox games in EmulationStation: the system's or a game's"
echo "Advanced Settings > Emulator > xbased. Games: $roms_dir"

# EmulationStation reads es_systems/es_features only at start
killall -9 emulationstation 2>/dev/null
exit 0
