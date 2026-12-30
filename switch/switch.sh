#!/bin/bash
# Installer for the Nintendo Switch emulators. No questions: it installs them
# all, and running it again updates them:
#   Eden, Eden Nightly (both the PGO builds), Citron Neo, suyu,
#   Ryujinx, Ryujinx Canary, Kenji-NX
#
# Installs each one's latest Linux AppImage to
# /userdata/system/add-ons/switch and adds a Nintendo Switch system to
# EmulationStation, set up like Batocera's own emulators:
# - Eden runs games by default; pick another for a game (or the whole system)
#   under Emulator in ES's game or system settings. Each one's main settings
#   are in those menus too (Advanced options).
# - Hotkey+Start closes the game.
# - Each emulator's own window opens from F1 > Applications ("Eden (Switch)",
#   "Citron Neo (Switch)", ...): what you change there (settings, controllers)
#   is what your games use. Controllers come from ES until you change them
#   there (CONTROLS > CONTROLLER MAPPING in ES's Switch settings).
# - The keys (prod.keys, title.keys) in /userdata/bios/switch are shared.
#   Everything else is each emulator's own: the saves (with installed
#   firmware, updates and DLC) in its folder in /userdata/saves/switch, its
#   settings in its folder in /userdata/system/configs. A nightly build can't
#   touch the stable one's saves. Firmware is installed in each emulator's own
#   window.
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
# Optional: EDEN_URL, EDEN_NIGHTLY_URL, CITRON_URL, SUYU_URL, RYUJINX_URL,
# RYUJINX_CANARY_URL, KENJINX_URL=<direct .AppImage link> to install a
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
setup_revision=3

# The ids are switch_config.py's; each one's name in ES is "<id>-emu"
EMULATORS=(eden eden-nightly citron suyu ryujinx ryujinx-canary kenjinx)
declare -A NAME=(
    [eden]="Eden" [eden-nightly]="Eden Nightly" [citron]="Citron Neo" [suyu]="suyu"
    [ryujinx]="Ryujinx" [ryujinx-canary]="Ryujinx Canary" [kenjinx]="Kenji-NX"
)
declare -A URL_OVERRIDE=(
    [eden]="${EDEN_URL:-}" [eden-nightly]="${EDEN_NIGHTLY_URL:-}" [citron]="${CITRON_URL:-}"
    [suyu]="${SUYU_URL:-}" [ryujinx]="${RYUJINX_URL:-}" [ryujinx-canary]="${RYUJINX_CANARY_URL:-}"
    [kenjinx]="${KENJINX_URL:-}"
)

# unpacked <id>: whether the emulator is kept unpacked. Ryujinx refuses to run
# as root, so switch_config.py runs it and its forks in a user namespace
# (as-user.py), where an AppImage can't mount itself.
unpacked() {
    case "$1" in ryujinx|ryujinx-canary|kenjinx) return 0 ;; *) return 1 ;; esac
}

# program <id>: the emulator's program
program() {
    if unpacked "$1"; then echo "$install_dir/$1/AppRun"; else echo "$install_dir/$1.AppImage"; fi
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

# release_asset <release link> <name pattern>: "<version> <link>" of the file
# in a GitHub or Forgejo release whose name matches. "{tag}" in the pattern is
# the release's tag. The version is the tag, or for a rolling tag (its name
# doesn't change with the build) the file's name.
release_asset() {
    curl -fsSL --max-time 20 "$1" | python3 -c '
import json, re, sys
r = json.load(sys.stdin)
tag = r["tag_name"]
pattern = sys.argv[1].replace("{tag}", re.escape(tag))
for a in r.get("assets", []):
    if re.fullmatch(pattern, a["name"]):
        print(a["name"] if tag.startswith("nightly-") else tag, a["browser_download_url"])
        break' "$2"
}

# latest <id>: "<version> <AppImage link>" of the emulator's latest Linux
# x86_64 build, from its project's own release feed
latest() {
    case "$1" in
        eden)
            release_asset https://stable.eden-emu.dev/latest/release.json \
                'Eden-Linux-{tag}-amd64-clang-pgo\.AppImage' ;;
        eden-nightly)
            release_asset https://nightly.eden-emu.dev/latest/release.json \
                'Eden-Linux-[0-9a-f]+-amd64-clang-pgo\.AppImage' ;;
        citron)
            # Off GitHub since November 2026: its own server, nightlies only
            release_asset https://git.mythrax-rs.org/api/v1/repos/Citron-NEO/CI/releases/tags/nightly-linux \
                'Citron-linux-nightly-[0-9a-f]+-x86_64\.AppImage' ;;
        suyu)
            release_asset https://api.github.com/repos/suyu-emu/suyu-main/releases/latest \
                'suyu-linux-x86_64\.AppImage' ;;
        ryujinx)
            release_asset https://git.ryujinx.app/api/v1/repos/ryubing/ryujinx/releases/latest \
                '.*-x64\.AppImage' ;;
        ryujinx-canary)
            release_asset https://git.ryujinx.app/api/v1/repos/ryubing/canary/releases/latest \
                '.*-x64\.AppImage' ;;
        kenjinx)
            release_asset https://git.ryujinx.app/api/v1/repos/projects/Kenji-NX/releases/latest \
                '.*-linux_x64\.AppImage' ;;
    esac
}

# installed_version <id>
installed_version() {
    cat "$install_dir/$1.version" 2>/dev/null || echo none
}

# register <id=version>...: tell BUA's updater which builds these are
# (bua_register is there when BUA runs this). An update is offered when the
# builds or setup_revision differ from what was installed.
register() {
    type bua_register >/dev/null 2>&1 || return 0
    local entry label="" builds=""
    for entry in "$@"; do
        label+="${label:+, }${NAME[${entry%%=*}]} ${entry#*=}"
        builds+="${entry%%=*}:${entry#*=}|"
    done
    bua_register "$label" "" "" "" reinstall "" "" "" "${builds}setup:$setup_revision"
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
    if unpacked "$id"; then
        tmp=$(mktemp -d -p "$install_dir")
        (cd "$tmp" && "$file.tmp" --appimage-extract >/dev/null 2>&1)
        rm -f "$file.tmp"
        if [ ! -x "$tmp/squashfs-root/AppRun" ]; then
            rm -rf "$tmp"
            echo "Could not unpack ${NAME[$id]}. Not installed."
            return 1
        fi
        pkill -f "$install_dir/$id/" >/dev/null 2>&1
        rm -rf "${install_dir:?}/$id"
        mv "$tmp/squashfs-root" "$install_dir/$id"
        rm -rf "$tmp"
    else
        pkill -f "$file" >/dev/null 2>&1
        mv -f "$file.tmp" "$file"
    fi
    echo "$version" > "$install_dir/$id.version"
}

# app_icon <id>: the emulator's icon (the AppImage's .DirIcon), for
# F1 > Applications: <id>.png. An SVG is converted, as Batocera's F1 window
# can't show those.
app_icon() {
    local id="$1" tmp="" icon link=".DirIcon" root
    if [ -d "$install_dir/$id" ]; then
        # Unpacked
        icon=$(readlink -f "$install_dir/$id/.DirIcon")
    else
        tmp=$(mktemp -d)
        root="$tmp/squashfs-root"
        # .DirIcon can be a link to a link: each is taken out in turn
        for _ in 1 2 3 4 5; do
            (cd "$tmp" && "$install_dir/$id.AppImage" --appimage-extract "$link" >/dev/null 2>&1)
            icon="$root/$link"
            [ -L "$icon" ] || break
            link=$(realpath -ms --relative-to="$root" "$(dirname "$icon")/$(readlink "$icon")")
        done
    fi
    if [ -f "$icon" ]; then
        if head -c 4096 "$icon" | grep -aq '<svg'; then
            rsvg-convert -a -w 256 -h 256 -o "$install_dir/$id.png" "$icon" ||
                echo "The icon of ${NAME[$id]} could not be converted"
        else
            cp -f "$icon" "$install_dir/$id.png"
        fi
        rm -f "$install_dir/$id.svg"
    fi
    [ -z "$tmp" ] || rm -rf "$tmp"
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
    fail "The Switch emulators are installed here for x86_64 only. This machine is $(uname -m)."
fi

# BUA's updater checking for an update: report the latest builds, install
# nothing. An emulator whose site doesn't answer counts as unchanged, so one
# that is down doesn't stop the others' updates.
if [ -n "${BUA_REGISTRATION_ONLY:-}" ]; then
    builds=()
    answered=""
    for id in "${EMULATORS[@]}"; do
        version=""
        read -r version _ < <(latest "$id" 2>/dev/null)
        [ -n "$version" ] && answered=1
        builds+=("$id=${version:-$(installed_version "$id")}")
    done
    [ -n "$answered" ] || exit 1
    register "${builds[@]}"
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

# The emulators first: if none can be downloaded, nothing else changes
installed=()
for id in "${EMULATORS[@]}"; do
    if install_appimage "$id"; then
        installed+=("$id")
    elif [ -x "$(program "$id")" ] && [ -f "$install_dir/$id.version" ]; then
        echo "Keeping the ${NAME[$id]} already installed ($(cat "$install_dir/$id.version"))."
        installed+=("$id")
    fi
done
[ ${#installed[@]} -gt 0 ] || fail "None of the emulators could be downloaded. Check the internet connection and try again."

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
    # A package plus the dist-info that registers its emulators
    echo "Installing the batocera-launch emulators..."
    plugin_dir="$user_site/batocera_launch_switch"
    dist_info="$user_site/batocera_launch_switch-1.0.dist-info"
    mkdir -p "$plugin_dir" "$dist_info"
    wget -q -O "$plugin_dir/__init__.py" "$base_url/launch/batocera_launch_switch/__init__.py" \
        || fail "Failed to download the batocera-launch emulators."
    printf 'Metadata-Version: 2.1\nName: batocera-launch-switch\nVersion: 1.0\n' > "$dist_info/METADATA"
    cat > "$dist_info/entry_points.txt" <<'ENTRY_POINTS'
[batocera_launch.emulators]
eden-emu = batocera_launch_switch:Eden
eden-nightly-emu = batocera_launch_switch:EdenNightly
citron-emu = batocera_launch_switch:Citron
suyu-emu = batocera_launch_switch:Suyu
ryujinx-emu = batocera_launch_switch:Ryujinx
ryujinx-canary-emu = batocera_launch_switch:RyujinxCanary
kenjinx-emu = batocera_launch_switch:KenjiNx
ENTRY_POINTS
    rm -rf "$install_dir/generator"
else
    echo "Installing the generators..."
    # BUA's Python hook lets emulatorlauncher find add-ons' generators
    if [ ! -f "$user_site/usercustomize.py" ]; then
        mkdir -p "$user_site"
        wget -q -O "$user_site/usercustomize.py" "$app_url/usercustomize.py"
    fi
    # Eden's holds what they share; the others are copies of one file
    for id in "${EMULATORS[@]}"; do
        gen="$id-emu"
        source="other-emuGenerator.py"
        [ "$id" = eden ] && source="eden-emu/eden-emuGenerator.py"
        mkdir -p "$install_dir/generator/$gen"
        : > "$install_dir/generator/$gen/__init__.py"
        fetch "generator/$source" "$install_dir/generator/$gen/${gen}Generator.py" \
            || fail "Failed to download the $gen generator."
    done
fi

# configs/yuzu is where older packs kept Eden: their controls, even if the pack
# itself is already gone
[ -d /userdata/system/configs/yuzu ] && [ ! -L /userdata/system/configs/yuzu ] \
    && { [ -L /userdata/system/configs/eden ] || [ ! -e /userdata/system/configs/eden ]; } && adopt=1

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
Nintendo Switch games: .nsp, .xci, .nsz or .xcz files.

Emulators: Eden, Eden Nightly, Citron Neo, suyu, Ryujinx, Ryujinx Canary
  and Kenji-NX. Eden runs games by default. To use another for a game,
  pick it under Emulator in the game's settings (or in the Switch system
  settings for every game).
Keys (shared): prod.keys and title.keys in /userdata/bios/switch
Saves: each emulator has its own folder in /userdata/saves/switch, with its
  firmware, updates and DLC. Saves are not shared between emulators.
Firmware: install it in each emulator's own window, in F1 > Applications
  (Eden, Eden Nightly, Citron Neo, suyu: Tools > Install Firmware; Ryujinx,
  Ryujinx Canary, Kenji-NX: in the Actions or Tools menu).

What you change in an emulator's own window is what your games use; the
controllers come from EmulationStation until you change them there.

Updates and DLC: Eden, Eden Nightly, Citron Neo and suyu install them from
their window (File > Install Files to NAND); Ryujinx, Ryujinx Canary and
Kenji-NX load them from /userdata/roms/switch_update by themselves. Not here:
EmulationStation would list them as games.
EOF
fi

# Games' and the system's emulator chosen with older Switch packs (eden,
# yuzu, citron, ryujinx, ...): the add-on's. Yuzu and Sudachi, which are gone,
# become Eden. Also the upscaling filters earlier versions offered for Eden
# that its stable version doesn't have.
known=$(IFS='|'; echo "${EMULATORS[*]}")
if [ -f "$batocera_conf" ]; then
    sed -i -E \
        -e "/^switch(\\[\"[^\"]*\"\\])?\\.(core|emulator)=($known)-emu\$/b" \
        -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=[Rr]yujinx[^[:space:]]*$/\1=ryujinx-emu/' \
        -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=citron[^[:space:]]*$/\1=citron-emu/' \
        -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=suyu[^[:space:]]*$/\1=suyu-emu/' \
        -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=(eden|yuzu|sudachi)[^[:space:]]*$/\1=eden-emu/' \
        -e '/^switch(\["[^"]*"\])?\.eden_scaling_filter=1[345]$/d' \
        "$batocera_conf"
fi

# Batocera has no Switch emulator of its own to default to (Batocera 43
# defaults to its Citron, which isn't installed): Eden, unless another of the
# add-on's is picked and installed. No bezels for Switch.
default=$(grep -E '^switch\.emulator=' "$batocera_conf" 2>/dev/null | tail -n 1 | cut -d= -f2)
default="${default%-emu}"
if [[ " ${installed[*]} " != *" ${default:-none} "* ]]; then
    default="${installed[0]}"
    set_conf switch.emulator "$default-emu"
    set_conf switch.core "$default-emu"
fi
grep -q '^switch\.bezel=' "$batocera_conf" 2>/dev/null || set_conf switch.bezel none

# Finish
echo
builds=()
for id in "${EMULATORS[@]}"; do
    builds+=("$id=$(installed_version "$id")")
    if [ -f "$install_dir/$id.version" ]; then
        echo "${NAME[$id]}: $(cat "$install_dir/$id.version")"
    else
        echo "${NAME[$id]}: not installed (the download failed; run the installer again to retry)"
    fi
done
register "${builds[@]}"
echo "Installation complete. Put your keys (prod.keys, title.keys) in /userdata/bios/switch"
echo "and your games in $rom_dir. Install the firmware from each emulator's"
echo "own window in F1 > Applications."
killall -9 emulationstation
