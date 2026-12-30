#!/bin/bash
# Installer for the Nintendo Switch emulators Eden and Ryujinx. No questions:
# it installs both, and running it again updates them.
#
# Installs each one's latest stable Linux AppImage to
# /userdata/system/add-ons/switch and adds a Nintendo Switch system to
# EmulationStation, set up like Batocera's own emulators:
# - Eden runs games by default; pick Ryujinx for a game (or the whole system)
#   under Emulator in ES's game or system settings. Each one's main settings
#   are in those menus too (Advanced options).
# - Hotkey+Start closes the game.
# - Each emulator's own window opens from F1 > Applications ("Eden (Switch)",
#   "Ryujinx (Switch)"): what you change there (settings, controllers) is what
#   your games use. Controllers come from ES until you change them there
#   (CONTROLS > CONTROLLER MAPPING in ES's Switch settings).
# - The keys (prod.keys, title.keys) in /userdata/bios/switch, shared by
#   both; the saves (with installed firmware, updates and DLC) in
#   /userdata/saves/switch/eden and /userdata/saves/switch/ryujinx; each
#   emulator's settings in /userdata/system/configs/eden and
#   /userdata/system/configs/Ryujinx. Firmware is installed in each emulator's
#   own window.
# - Games go in /userdata/roms/switch (.nsp, .xci, .nsz, .xcz).
# The Switch list in ES holds only your games: the emulators open from F1.
#
# TODO: bring back the Nextendo builds (Citron Nextendo, Ryujinx Nextendo)
# as an option once Nextendo (github.com/NextendoNetwork) is back up. It went
# down in December 2026 with no date for its return, so it's left out for now.
#
# Replaces the previous Switch pack, which earlier versions of this add-on
# installed: its keys, Eden and Ryujinx folders (settings, installed firmware,
# updates and saves) and each game's chosen emulator carry over
# (extra/remove-old-pack.sh, then switch_config.py --setup).
#
# Batocera 44 replaced configgen/emulatorlauncher with batocera-launch, which
# finds emulators through Python entry points, so the installer reads the
# Batocera version and installs the matching launcher.
# Optional: EDEN_URL, RYUJINX_URL=<direct .AppImage link> to install a
# specific build.

# Variables
install_dir="/userdata/system/add-ons/switch"
es_config_dir="/userdata/system/configs/emulationstation"
rom_dir="/userdata/roms/switch"
update_dir="/userdata/roms/switch_update"
batocera_conf="/userdata/system/batocera.conf"
# Python's per-user site-packages, as seen by EmulationStation (HOME=/userdata/system)
user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())')
base_url="${SWITCH_BASE_URL:-https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/switch}"
app_url="${BUA_APP_URL:-https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/app}"

# Raise when installs made by an earlier version of this script need it run
# again (new files, moved folders): BUA's updater then offers the update
setup_revision=1

EMULATORS=(eden ryujinx)
declare -A NAME=([eden]="Eden" [ryujinx]="Ryujinx")
declare -A URL_OVERRIDE=([eden]="${EDEN_URL:-}" [ryujinx]="${RYUJINX_URL:-}")

# program <id>: the emulator's program. Ryujinx is kept unpacked: it refuses
# to run as root, so switch_config.py runs it in a user namespace
# (as-user.py), where an AppImage can't mount itself.
program() {
    case "$1" in
        ryujinx) echo "$install_dir/ryujinx/AppRun" ;;
        *) echo "$install_dir/$1.AppImage" ;;
    esac
}

fail() {
    echo "$1"
    rm -f "$install_dir"/*.AppImage.tmp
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

# fetch <file in the add-on> <destination>
fetch() {
    wget -q -O "$2" "$base_url/$1" && [ -s "$2" ]
}

# latest <id>: "<version> <AppImage link>" of the emulator's latest stable
# Linux x86_64 build, from its project's own release feed
latest() {
    case "$1" in
        eden)
            curl -fsSL --max-time 20 https://stable.eden-emu.dev/latest/release.json | python3 -c '
import json, sys
r = json.load(sys.stdin)
tag = r["tag_name"]
for a in r.get("assets", []):
    if a["name"] == f"Eden-Linux-{tag}-amd64-clang-pgo.AppImage":
        print(tag, a["browser_download_url"])
        break'
            ;;
        ryujinx)
            curl -fsSL --max-time 20 https://git.ryujinx.app/api/v1/repos/ryubing/ryujinx/releases/latest | python3 -c '
import json, sys
r = json.load(sys.stdin)
for a in r.get("assets", []):
    if a["name"].endswith("-x64.AppImage"):
        print(r["tag_name"], a["browser_download_url"])
        break'
            ;;
    esac
}

# register <eden version> <ryujinx version>: tell BUA's updater which builds
# these are (bua_register is there when BUA runs this). An update is offered
# when the latest builds or setup_revision differ from what was installed.
register() {
    type bua_register >/dev/null 2>&1 || return 0
    bua_register "Eden ${1:-none}, Ryujinx ${2:-none}" "" "" "" reinstall \
        "" "" "" "eden:${1:-none}|ryujinx:${2:-none}|setup:$setup_revision"
}

# install_appimage <id>: download the latest AppImage unless it is the one
# installed, keeping the one installed until the new one is complete
install_appimage() {
    local id="$1" version url file="$install_dir/$1.AppImage" tmp
    if [ -n "${URL_OVERRIDE[$id]}" ]; then
        url="${URL_OVERRIDE[$id]}"
        version=$(basename "$url")
    else
        read -r version url < <(latest "$id" 2>/dev/null)
    fi
    if [ -z "$url" ]; then
        echo "Could not find ${NAME[$id]}'s latest Linux AppImage."
        return 1
    fi
    if [ -x "$(program "$id")" ] && [ "$(cat "$install_dir/$id.version" 2>/dev/null)" = "$version" ]; then
        echo "${NAME[$id]} $version is already installed."
        return 0
    fi
    echo "Downloading ${NAME[$id]} $version..."
    if ! wget -q --show-progress -O "$file.tmp" "$url"; then
        rm -f "$file.tmp"
        echo "Failed to download ${NAME[$id]}."
        return 1
    fi
    if [ "$(head -c4 "$file.tmp" | od -An -c | tr -d ' ')" != '177ELF' ]; then
        rm -f "$file.tmp"
        echo "${NAME[$id]}'s download is not an AppImage. Not installed."
        return 1
    fi
    chmod +x "$file.tmp"
    if [ "$id" = "ryujinx" ]; then
        tmp=$(mktemp -d -p "$install_dir")
        (cd "$tmp" && "$file.tmp" --appimage-extract >/dev/null 2>&1)
        rm -f "$file.tmp"
        if [ ! -x "$tmp/squashfs-root/AppRun" ]; then
            rm -rf "$tmp"
            echo "Could not unpack ${NAME[$id]}. Not installed."
            return 1
        fi
        pkill -f "$install_dir/ryujinx/" >/dev/null 2>&1
        rm -rf "$install_dir/ryujinx"
        mv "$tmp/squashfs-root" "$install_dir/ryujinx"
        rm -rf "$tmp"
    else
        pkill -f "$file" >/dev/null 2>&1
        mv -f "$file.tmp" "$file"
    fi
    echo "$version" > "$install_dir/$id.version"
}

# app_icon <id>: the emulator's icon (the AppImage's .DirIcon), for
# F1 > Applications
app_icon() {
    local id="$1" tmp icon
    if [ -d "$install_dir/$id" ]; then
        # Unpacked
        icon=$(readlink -f "$install_dir/$id/.DirIcon")
        [ -f "$icon" ] && cp -f "$icon" "$install_dir/$id.png"
        return
    fi
    tmp=$(mktemp -d)
    (cd "$tmp" && "$install_dir/$id.AppImage" --appimage-extract .DirIcon >/dev/null 2>&1)
    icon="$tmp/squashfs-root/.DirIcon"
    if [ -L "$icon" ]; then
        (cd "$tmp" && "$install_dir/$id.AppImage" --appimage-extract "$(readlink "$icon")" >/dev/null 2>&1)
        icon="$tmp/squashfs-root/$(readlink "$icon")"
    fi
    [ -f "$icon" ] && cp -f "$icon" "$install_dir/$id.png"
    rm -rf "$tmp"
}

# Team Pixel Nostalgia's RGS build comes with Switch of its own: installing
# this add-on over it would replace RGS's Switch system in EmulationStation
if [ -f /userdata/system/rgs.version ]; then
    msg="Team Pixn comes with Switch. This add-on isn't needed and was not installed."
    echo "$msg"
    { dialog --title "Switch" --msgbox "$msg" 7 60 </dev/tty >/dev/tty && clear >/dev/tty; } 2>/dev/null
    exit 0
fi

if [ "$(uname -m)" != "x86_64" ]; then
    fail "Eden and Ryujinx are installed here for x86_64 only. This machine is $(uname -m)."
fi

# BUA's updater checking for an update: report the latest builds, install
# nothing
if [ -n "${BUA_REGISTRATION_ONLY:-}" ]; then
    read -r eden_latest _ < <(latest eden 2>/dev/null)
    read -r ryujinx_latest _ < <(latest ryujinx 2>/dev/null)
    [ -n "$eden_latest" ] && [ -n "$ryujinx_latest" ] || exit 1
    register "$eden_latest" "$ryujinx_latest"
    exit 0
fi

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
# -I keeps the per-user folders and the current directory out, so only the
# system's own packages count
python3 -I -c "import $package" 2>/dev/null \
    || fail "Batocera $major should have $launcher, but $package is missing. Nothing was installed."
echo "Launcher: $launcher"

# BUA's uninstall helpers, used to remove the old Switch pack
helpers="$(curl -fsSL "$app_url/bua_uninstall_helpers.sh")" \
    || fail "Could not download BUA's helpers. Check the internet connection and try again."
eval "$helpers"

mkdir -p "$install_dir"

# The emulators first: if neither can be downloaded, nothing else changes
installed=()
for id in "${EMULATORS[@]}"; do
    if install_appimage "$id"; then
        installed+=("$id")
    elif [ -x "$(program "$id")" ] && [ -f "$install_dir/$id.version" ]; then
        echo "Keeping the ${NAME[$id]} already installed ($(cat "$install_dir/$id.version"))."
        installed+=("$id")
    fi
done
[ ${#installed[@]} -gt 0 ] || fail "Neither Eden nor Ryujinx could be downloaded. Check the internet connection and try again."

# The add-on's own files
echo "Downloading the add-on's files..."
tmp=$(mktemp -d)
for file in extra/switch_config.py extra/as-user.py extra/ryujinx-config.json extra/remove-old-pack.sh \
    extra/es_systems_switch.cfg extra/es_features_switch.cfg; do
    fetch "$file" "$tmp/$(basename "$file")" || { rm -rf "$tmp"; fail "Failed to download $file."; }
done

# The previous pack, if there: removed, keeping the data the add-on uses
. "$tmp/remove-old-pack.sh"
adopt=""
if old_switch_pack_present; then
    remove_old_switch_pack
    adopt=1
fi

install -m 755 "$tmp/switch_config.py" "$tmp/as-user.py" "$install_dir/"
install -m 644 "$tmp/ryujinx-config.json" "$install_dir/"
mkdir -p "$es_config_dir"
install -m 644 "$tmp/es_systems_switch.cfg" "$tmp/es_features_switch.cfg" "$es_config_dir/"
rm -rf "$tmp"
if [ "$launcher" = "batocera-launch" ]; then
    sed -i 's|<command>emulatorlauncher |<command>batocera-launch |' "$es_config_dir/es_systems_switch.cfg"
fi

# The launchers for this Batocera
if [ "$launcher" = "batocera-launch" ]; then
    # A package plus the dist-info that registers it as the "eden-emu" and
    # "ryujinx-emu" emulators
    echo "Installing the batocera-launch emulators..."
    plugin_dir="$user_site/batocera_launch_switch"
    dist_info="$user_site/batocera_launch_switch-1.0.dist-info"
    mkdir -p "$plugin_dir" "$dist_info"
    wget -q -O "$plugin_dir/__init__.py" "$base_url/launch/batocera_launch_switch/__init__.py" \
        || fail "Failed to download the batocera-launch emulators."
    printf 'Metadata-Version: 2.1\nName: batocera-launch-switch\nVersion: 1.0\n' > "$dist_info/METADATA"
    printf '[batocera_launch.emulators]\neden-emu = batocera_launch_switch:Eden\nryujinx-emu = batocera_launch_switch:Ryujinx\n' \
        > "$dist_info/entry_points.txt"
    rm -rf "$install_dir/generator"
else
    echo "Installing the generators..."
    # BUA's Python hook lets emulatorlauncher find add-ons' generators
    if [ ! -f "$user_site/usercustomize.py" ]; then
        mkdir -p "$user_site"
        wget -q -O "$user_site/usercustomize.py" "$app_url/usercustomize.py"
    fi
    for gen in eden-emu ryujinx-emu; do
        mkdir -p "$install_dir/generator/$gen"
        wget -q -O "$install_dir/generator/$gen/__init__.py" "$base_url/generator/$gen/__init__.py" \
            && wget -q -O "$install_dir/generator/$gen/${gen}Generator.py" "$base_url/generator/$gen/${gen}Generator.py" \
            || fail "Failed to download the $gen generator."
    done
fi

# Folders: what an older pack or version left is moved into place (renames,
# never replacing a file)
mkdir -p /userdata/bios/switch
python3 "$install_dir/switch_config.py" --setup || fail "Could not set up the emulators' folders."
# The old pack wrote the controllers from ES itself: they keep coming from ES
# until changed in the emulator's window
[ -n "$adopt" ] && python3 "$install_dir/switch_config.py" --adopt-controls

# Each emulator's own window, in F1 > Applications: started through the
# launcher with the rom "config", as Batocera's own F1 entries do, so it gets
# the same folders and settings as the games. /usr/share/applications is reset
# at boot, so a copy is kept with the add-on and put back by custom.sh.
cat > "$install_dir/switch-config.sh" <<CONFIG
#!/bin/bash
[ -n "\$DISPLAY" ] || export DISPLAY=\$(getLocalXDisplay)
exec $launcher -system switch -rom config -emulator "\$1"
CONFIG
chmod +x "$install_dir/switch-config.sh"
desktop_dir="/usr/share/applications"
persistent_dir="$install_dir/desktop"
restore_script="$install_dir/restore-desktop.sh"
mkdir -p "$persistent_dir"
for id in "${EMULATORS[@]}"; do
    name="${NAME[$id]}"
    file="switch-$id.desktop"
    if [ ! -x "$(program "$id")" ]; then
        rm -f "$persistent_dir/$file" "$desktop_dir/$file"
        continue
    fi
    app_icon "$id"
    cat > "$persistent_dir/$file" <<DESKTOP
[Desktop Entry]
Version=1.0
Type=Application
Name=$name (Switch)
Comment=Settings, controllers and firmware for the Switch games
Exec=$install_dir/switch-config.sh $id-emu
Icon=$install_dir/$id.png
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
    chmod +x "$persistent_dir/$file"
    install -m 755 "$persistent_dir/$file" "$desktop_dir/"
done
cat > "$restore_script" <<RESTORE
#!/bin/bash
# Puts the Switch emulators' F1 > Applications entries back after a reboot
for f in "$persistent_dir"/*.desktop; do
    [ -f "\$f" ] || continue
    [ -f "$desktop_dir/\$(basename "\$f")" ] || install -m 755 "\$f" "$desktop_dir/"
done
RESTORE
chmod +x "$restore_script"
touch "$BUA_CUSTOM_SH"
if ! grep -qF "$restore_script" "$BUA_CUSTOM_SH"; then
    [ -n "$(tail -c1 "$BUA_CUSTOM_SH")" ] && echo >> "$BUA_CUSTOM_SH"
    echo "bash \"$restore_script\" &" >> "$BUA_CUSTOM_SH"
fi
chmod +x "$BUA_CUSTOM_SH"

# The games folders (each may be a link to another drive, which can be unplugged)
[ -L "$rom_dir" ] || mkdir -p "$rom_dir"
[ -L "$update_dir" ] || mkdir -p "$update_dir"
if [ -d "$rom_dir" ]; then
    cat > "$rom_dir/_info.txt" <<'EOF'
Nintendo Switch games for Eden and Ryujinx: .nsp, .xci, .nsz or .xcz files.

Keys (both emulators): prod.keys and title.keys in /userdata/bios/switch
Saves: /userdata/saves/switch/eden (nand/user/save) and
  /userdata/saves/switch/ryujinx (bis/user/save)
Firmware: install it in each emulator's own window, in F1 > Applications
  (Eden (Switch): Tools > Install Firmware; Ryujinx (Switch): Actions >
  Install Firmware).

Eden runs games by default. To use Ryujinx for a game, pick it under Emulator
in the game's settings (or in the Switch system settings for every game).
What you change in an emulator's own window is what your games use; the
controllers come from EmulationStation until you change them there.

Updates and DLC: Eden installs them from its window (File > Install Files to
NAND); Ryujinx loads them from /userdata/roms/switch_update by itself. Not
here: EmulationStation would list them as games.
EOF
fi

# Games' and the system's emulator chosen with older Switch packs (eden,
# yuzu, citron, ryujinx, ...): the add-on's Eden or Ryujinx
if [ -f "$batocera_conf" ]; then
    sed -i -E \
        -e '/^switch(\["[^"]*"\])?\.(core|emulator)=(eden-emu|ryujinx-emu)$/b' \
        -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=[Rr]yujinx[^[:space:]]*$/\1=ryujinx-emu/' \
        -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=(eden|yuzu|citron|sudachi|suyu)[^[:space:]]*$/\1=eden-emu/' \
        "$batocera_conf"
fi

# Batocera has no Switch emulator of its own to default to (Batocera 43
# defaults to its Citron, which isn't installed): Eden, unless Ryujinx is
# picked. No bezels for Switch.
case "$(grep -E '^switch\.emulator=' "$batocera_conf" 2>/dev/null | cut -d= -f2)" in
    eden-emu|ryujinx-emu) ;;
    *) set_conf switch.emulator eden-emu; set_conf switch.core eden-emu ;;
esac
if [ ! -x "$(program eden)" ]; then
    set_conf switch.emulator ryujinx-emu
    set_conf switch.core ryujinx-emu
fi
grep -q '^switch\.bezel=' "$batocera_conf" 2>/dev/null || set_conf switch.bezel none

# Finish
echo
for id in "${EMULATORS[@]}"; do
    if [ -f "$install_dir/$id.version" ]; then
        echo "${NAME[$id]}: $(cat "$install_dir/$id.version")"
    else
        echo "${NAME[$id]}: not installed (the download failed; run the installer again to retry)"
    fi
done
register "$(cat "$install_dir/eden.version" 2>/dev/null)" "$(cat "$install_dir/ryujinx.version" 2>/dev/null)"
echo "Installation complete. Put your keys (prod.keys, title.keys) in /userdata/bios/switch"
echo "and your games in $rom_dir. Install the firmware from each emulator's"
echo "own window in F1 > Applications."
killall -9 emulationstation
