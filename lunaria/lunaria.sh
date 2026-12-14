#!/bin/bash
# Installer for Lunaria, a translation layer that runs Android games (.apk,
# .xapk, .apks, .apkm, .aab) and iOS games (.ipa) on Linux.
# Installs a Linux build from KevoBato/lunaria (Lunaria plus BUA's controller
# and game fixes) to /userdata/system/add-ons/lunaria
# and adds Android and iOS systems to EmulationStation (Hotkey+Start exits).
# Lunaria's own launcher window (installed apps, settings) opens from the
# "Lunaria Launcher" entry in the Android list and from F1 > Applications.
# Android games go in /userdata/roms/android and iOS games in
# /userdata/roms/ios; their data is kept in /userdata/saves/android and
# /userdata/saves/ios.
# Controller: Android games get the pad as an Android controller, mapped from
# the pads configured in EmulationStation. Games that only take touches can
# use pointer mode instead: copy /userdata/system/configs/lunaria/pointer.keys
# next to the game as <game>.apk.keys (left stick moves the touch pointer,
# A taps, B is Android Back, R3 opens Lunaria's menu). iOS games and
# Lunaria's launcher always use pointer mode. Hotkey+Start quits, even if a
# game has hung.
# Batocera 44 replaced configgen/emulatorlauncher with batocera-launch, which
# finds emulators through Python entry points, so the installer reads the
# Batocera version and installs the matching launcher.
# Lunaria changes quickly and a new release can break games that worked, so
# the installer uses a release that was tested on Batocera (see
# lunaria_version below).
# Optional: LUNARIA_VERSION=<KevoBato/lunaria release tag> or
# LUNARIA_VERSION=latest to install another release, or
# LUNARIA_URL=<direct .tar.gz link> to install a specific build.
# LUNARIA_SRC=<URL of this add-on's folder> installs the add-on files from
# somewhere else (for testing a branch).

# Variables
install_dir="/userdata/system/add-ons/lunaria"
es_config_dir="/userdata/system/configs/emulationstation"
evmapy_dir="/userdata/system/configs/evmapy"
config_dir="/userdata/system/configs/lunaria"
rom_dir="/userdata/roms/android"
ios_rom_dir="/userdata/roms/ios"
batocera_conf="/userdata/system/batocera.conf"
work_dir="/userdata/system/.lunaria-install-tmp"
# Python's per-user site-packages, as seen by EmulationStation (HOME=/userdata/system)
user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())')
base_url="${LUNARIA_SRC:-https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/lunaria}"
bua_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/app"
# Builds come from KevoBato/lunaria: upstream Lunaria (yui0/lunaria) with
# Android controller support and the fixes the games below needed. Upstream's
# own releases have no controller support.
# Tested release: 2026.12.14-bua.4 plays Shattered Pixel Dungeon with the pad
# (saves kept, also on Hotkey+Start), reaches the title screen of Black
# Clover: Asta Fight, and plays the iOS games Sonic 4 Episode I 1.5.4 and
# Ms. PAC-MAN 4.1.2 (portrait, fullscreen with bars) on Batocera 44 (x86_64),
# also on a portrait (turned) TV on Batocera 43.
lunaria_version="${LUNARIA_VERSION:-2026.12.14-bua.4}"
if [ "$lunaria_version" = "latest" ]; then
    releases_api="https://api.github.com/repos/KevoBato/lunaria/releases?per_page=10"
else
    releases_api="https://api.github.com/repos/KevoBato/lunaria/releases/tags/$lunaria_version"
fi

fail() {
    echo "$1"
    rm -rf "$work_dir"
    exit 1
}

# set_conf key value: add or update a line in batocera.conf
set_conf() {
    if grep -q "^$1=" "$batocera_conf" 2>/dev/null; then
        sed -i "s|^$1=.*|$1=$2|" "$batocera_conf"
    else
        [ -f "$batocera_conf" ] && [ -n "$(tail -c1 "$batocera_conf")" ] && echo >> "$batocera_conf"
        echo "$1=$2" >> "$batocera_conf"
    fi
}

# Lunaria has Linux builds for x86_64 and aarch64
arch=$(uname -m)
case "$arch" in
    x86_64|aarch64) ;;
    *) fail "Lunaria only has x86_64 and aarch64 Linux builds. This machine is $arch." ;;
esac

# Pick the launcher by Batocera version: 44 and later use batocera-launch,
# 43 and earlier use configgen's emulatorlauncher.
batocera_version=$(batocera-version 2>/dev/null)
major=$(echo "$batocera_version" | grep -o '^[0-9]*')
echo "Batocera version: ${batocera_version:-unknown}"
[ -n "$major" ] || fail "Could not read the Batocera version."
if [ "$major" -ge 44 ]; then
    launcher="batocera-launch"
    package="batocera_launch.emulator"
else
    launcher="emulatorlauncher"
    package="configgen.generators"
fi
# Make sure that launcher is really there (early Batocera 44 test builds still
# had configgen). -I keeps the per-user folders and the current directory out,
# so only the system's own packages count.
python3 -I -c "import $package" 2>/dev/null \
    || fail "Batocera $major should have $launcher, but $package is missing. Lunaria was not installed."
echo "Launcher: $launcher"

# Ensure BUA Python hook is present (it lets emulatorlauncher find the generator)
if [ "$launcher" = "emulatorlauncher" ] && [ ! -f "$user_site/usercustomize.py" ]; then
    echo "Installing BUA Python hook..."
    mkdir -p "$user_site"
    wget -q --show-progress -O "$user_site/usercustomize.py" "$bua_url/usercustomize.py"
fi

# Find the official Linux build for this machine, unless one was given
lunaria_url="${LUNARIA_URL:-}"
digest=""
if [ -z "$lunaria_url" ]; then
    echo "Fetching Lunaria release $lunaria_version..."
    info=$(curl -fsSL "$releases_api" | python3 -c '
import json, sys
suffix = "-linux-" + sys.argv[1] + ".tar.gz"
data = json.load(sys.stdin)
# One release (by tag) or a list of them (latest)
for rel in (data if isinstance(data, list) else [data]):
    for a in rel.get("assets", []):
        if a["name"].endswith(suffix):
            print(a["browser_download_url"], a.get("digest") or "")
            sys.exit(0)
' "$arch")
    [ -n "$info" ] || fail "Failed to find a Lunaria Linux $arch build in release $lunaria_version."
    lunaria_url=${info%% *}
    digest=${info#* }
    [ "$digest" = "$info" ] && digest=""
fi

# Download and verify
rm -rf "$work_dir"
mkdir -p "$work_dir/extract"
echo "Downloading Lunaria..."
wget -q --show-progress -O "$work_dir/lunaria.tar.gz" "$lunaria_url" || fail "Failed to download Lunaria."

if [ -n "$digest" ]; then
    expected=${digest#sha256:}
    actual=$(sha256sum "$work_dir/lunaria.tar.gz" | cut -d' ' -f1)
    [ "$expected" = "$actual" ] || fail "Checksum mismatch (expected $expected, got $actual). Not installing."
    echo "Checksum OK."
fi

# Tell BUA's Updater which release was installed (only when BUA runs this
# installer with its updater package; otherwise bua_register isn't defined).
release_tag=$(echo "$lunaria_url" | sed -n 's#.*/releases/download/\([^/]*\)/.*#\1#p')
if [ -n "$release_tag" ] && declare -F bua_register >/dev/null 2>&1; then
    bua_register "$release_tag" "github_release" "KevoBato" "lunaria" "custom" "" "" "" "$release_tag"
fi

# Extract. Lunaria is closed first so its files can be replaced.
echo "Extracting..."
tar -xzf "$work_dir/lunaria.tar.gz" -C "$work_dir/extract" || fail "Failed to extract Lunaria."
binary=$(find "$work_dir/extract" -name lunaria -type f | head -n1)
[ -n "$binary" ] || fail "lunaria not found in the download."
# Games can rename the process (Unity shows as __MONO__), so match the path.
pkill -f "${install_dir}/lunari[a]( |$)" >/dev/null 2>&1
mkdir -p "$install_dir"
cp -a "$(dirname "$binary")"/. "$install_dir"/ || fail "Failed to copy Lunaria to $install_dir."
rm -rf "$work_dir"
chmod +x "$install_dir/lunaria"

# The build carries the libraries of the machine it was built on. Where
# Batocera has its own copy, use that one: a second libwayland-client or
# libEGL in the process keeps Mesa from finding the display (black screen,
# "eglGetDisplay failed"). GLFW is kept: Lunaria's controller support is
# built and tested against the bundled one.
if [ -d "$install_dir/lib" ]; then
    mkdir -p "$install_dir/lib-unused"
    for lib in "$install_dir"/lib/*; do
        name=$(basename "$lib")
        case "$name" in libglfw.so*) continue ;; esac
        if [ -e "/usr/lib/$name" ] || [ -e "/lib/$name" ] || [ -e "/usr/lib64/$name" ]; then
            mv -f "$lib" "$install_dir/lib-unused/"
        fi
    done
fi

# Download the launcher for this Batocera and the launch wrapper
if [ "$launcher" = "batocera-launch" ]; then
    # A package plus the dist-info that registers it as the "lunaria" emulator
    echo "Downloading batocera-launch emulator..."
    plugin_dir="$user_site/batocera_launch_lunaria"
    dist_info="$user_site/batocera_launch_lunaria-1.0.dist-info"
    mkdir -p "$plugin_dir" "$dist_info"
    wget -q --show-progress -O "$plugin_dir/__init__.py" "$base_url/launch/batocera_launch_lunaria/__init__.py" \
        || fail "Failed to download the batocera-launch emulator."
    printf 'Metadata-Version: 2.1\nName: batocera-launch-lunaria\nVersion: 1.0\n' > "$dist_info/METADATA"
    printf '[batocera_launch.emulators]\nlunaria = batocera_launch_lunaria:Lunaria\n' > "$dist_info/entry_points.txt"
else
    echo "Downloading generator..."
    mkdir -p "$install_dir/generator/lunaria"
    wget -q --show-progress -O "$install_dir/generator/lunaria/__init__.py" "$base_url/generator/lunaria/__init__.py"
    wget -q --show-progress -O "$install_dir/generator/lunaria/lunariaGenerator.py" "$base_url/generator/lunaria/lunariaGenerator.py"
fi
wget -q --show-progress -O "$install_dir/lunaria-launch.sh" "$base_url/extra/lunaria-launch.sh" \
    || fail "Failed to download the launch script."
wget -q --show-progress -O "$install_dir/lunaria-exit.sh" "$base_url/extra/lunaria-exit.sh" \
    || fail "Failed to download the exit script."
wget -q --show-progress -O "$install_dir/lunaria-cursor.py" "$base_url/extra/lunaria-cursor.py" \
    || fail "Failed to download the pointer helper."
wget -q --show-progress -O "$install_dir/lunaria-downloads.py" "$base_url/extra/lunaria-downloads.py" \
    || fail "Failed to download the download helper."
chmod +x "$install_dir/lunaria-launch.sh" "$install_dir/lunaria-exit.sh"
wget -q --show-progress -O "$install_dir/lunaria-logo.png" "$base_url/extra/lunaria-logo.png"

# Settings: start from Lunaria's sample, and keep the user's on reinstall
mkdir -p "$config_dir" /userdata/saves/android /userdata/saves/ios
[ -f "$config_dir/lunaria.conf" ] || cp "$install_dir/lunaria.conf.sample" "$config_dir/lunaria.conf"

# Controller: android.keys only adds Hotkey+Start (quit); the rest of the pad
# reaches the game as an Android controller. pointer.keys is the pointer
# layout for touch-only games, iOS games and Lunaria's launcher. Both are
# replaced on every install so fixes arrive.
mkdir -p "$evmapy_dir"
wget -q --show-progress -O "$evmapy_dir/android.keys" "$base_url/extra/android.keys" \
    || fail "Failed to download the controller mapping."
wget -q --show-progress -O "$config_dir/pointer.keys" "$base_url/extra/pointer.keys" \
    || fail "Failed to download the pointer mapping."
cp -f "$config_dir/pointer.keys" "$evmapy_dir/ios.keys"

# Download and deploy the ES systems: Android and iOS
echo "Downloading ES config..."
mkdir -p "$es_config_dir"
# The ROM folders may be links to another drive, which can be unplugged
[ -L "$rom_dir" ] || mkdir -p "$rom_dir"
[ -L "$ios_rom_dir" ] || mkdir -p "$ios_rom_dir"
for system in android ios; do
    wget -q --show-progress -O "$es_config_dir/es_systems_$system.cfg" "$base_url/extra/es_systems_$system.cfg" \
        || fail "Failed to download the $system ES system."
    if [ "$launcher" = "batocera-launch" ]; then
        sed -i 's|<command>emulatorlauncher |<command>batocera-launch |' "$es_config_dir/es_systems_$system.cfg"
    fi
done

# "Lunaria Launcher" in the Android list opens Lunaria's own launcher
# (installed apps and settings). Done before ES restarts, so ES reads the
# entry instead of saving over it.
if [ -d "$rom_dir" ]; then
    echo "Adding Lunaria Launcher to the Android list..."
    launcher_entry="$rom_dir/Lunaria Launcher.lunaria"
    [ -f "$launcher_entry" ] || echo "Opens Lunaria's own launcher. Installed by BUA's Lunaria add-on." > "$launcher_entry"
    cp -f "$config_dir/pointer.keys" "$launcher_entry.keys"
    mkdir -p "$rom_dir/images"
    cp -f "$install_dir/lunaria-logo.png" "$rom_dir/images/lunaria-launcher.png"
    gamelist="$rom_dir/gamelist.xml"
    [ -s "$gamelist" ] || printf '<?xml version="1.0"?>\n<gameList>\n</gameList>\n' > "$gamelist"
    if command -v xmlstarlet >/dev/null \
        && ! xmlstarlet sel -t -c "/gameList/game[path='./Lunaria Launcher.lunaria']" "$gamelist" 2>/dev/null | grep -q .; then
        xmlstarlet ed -L \
            -s /gameList -t elem -n gameTMP \
            -s //gameTMP -t elem -n path -v "./Lunaria Launcher.lunaria" \
            -s //gameTMP -t elem -n name -v "Lunaria Launcher" \
            -s //gameTMP -t elem -n desc -v "Lunaria's own launcher: installed apps, settings and Google services." \
            -s //gameTMP -t elem -n image -v "./images/lunaria-launcher.png" \
            -r //gameTMP -v game \
            "$gamelist"
    fi
fi

# F1 > Applications entry for Lunaria's launcher window. /usr/share/applications
# is reset at boot, so a copy is kept in /userdata and put back by custom.sh.
echo "Creating desktop entry..."
desktop_file="/usr/share/applications/Lunaria.desktop"
persistent_desktop="$config_dir/Lunaria.desktop"
restore_script="$config_dir/restore_desktop_entry.sh"
cat > "$persistent_desktop" <<DESKTOP
[Desktop Entry]
Version=1.0
Type=Application
Name=Lunaria Launcher
Comment=Android apps: open and install apps, APKPure, Google services
Exec=$install_dir/lunaria-launch.sh
Icon=$install_dir/lunaria-logo.png
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
chmod +x "$persistent_desktop"
cp -f "$persistent_desktop" "$desktop_file"
chmod +x "$desktop_file"
cat > "$restore_script" <<RESTORE
#!/bin/bash
if [ ! -f "$desktop_file" ]; then
    cp "$persistent_desktop" "$desktop_file"
    chmod +x "$desktop_file"
fi
RESTORE
chmod +x "$restore_script"
touch /userdata/system/custom.sh
if ! grep -q "$restore_script" /userdata/system/custom.sh; then
    echo "bash \"$restore_script\" &" >> /userdata/system/custom.sh
fi
chmod +x /userdata/system/custom.sh

# Batocera has no emulator for android or ios, so set it (without this: "emulator
# missing"). Bezels would cover the game, so turn them off.
set_conf android.emulator lunaria
set_conf android.core lunaria
set_conf android.bezel none
set_conf ios.emulator lunaria
set_conf ios.core lunaria
set_conf ios.bezel none

# Finish
echo "Lunaria installation complete. Put your Android games (.apk, .xapk, .apks, .apkm, .aab) in $rom_dir"
echo "and your iOS games (.ipa) in $ios_rom_dir."
echo "If a game exits right away, check /userdata/system/logs/lunaria.log"
if [ -d /userdata/system/add-ons/android-bua ] || [ -e /userdata/system/configs/bat-drl/Android ]; then
    echo "The old Android (BlissOS) is still installed and still works from Ports."
    echo "Uninstalling Android in BUA removes it along with Lunaria."
fi
killall -9 emulationstation
