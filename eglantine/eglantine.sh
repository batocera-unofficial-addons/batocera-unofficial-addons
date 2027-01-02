#!/bin/bash
# Installer for the Switch 2 emulators: Eglantine (the main Switch 2
# emulator) and Lichii (a fork of it with its own game fixes). No questions:
# it installs both, and running it again updates them.
#
# Installs each one's latest Linux AppImage to /userdata/system/add-ons/eglantine
# and adds a Nintendo Switch 2 system to EmulationStation, set up like
# Batocera's own emulators:
# - Eglantine runs games by default; pick Lichii for a game (or the whole
#   system) under Emulator in ES's game or system settings. Each one's
#   main settings are in those menus too.
# - Hotkey+Start closes the game.
# - Each emulator's own window opens from F1 > Applications ("Eglantine
#   (Switch 2)", ...): what you change there (settings, controllers) is what
#   your games use. Controllers come from ES until you change them there
#   (CONTROLS > CONTROLLER MAPPING in ES's Switch 2 settings).
# - Keys and firmware, shared by both, in /userdata/bios/switch2 (keys/,
#   nand-system/); saves, shared too, in /userdata/saves/switch2; each
#   emulator's data (updates, DLC, ...) in /userdata/saves/switch2/<emulator>
#   and its settings in /userdata/system/configs/<emulator>.
# - Games go in /userdata/roms/switch2: a folder per game named "<Game>.sw2"
#   holding the dump (base/exefs/main, base/romfs, ...), or a .nup (NX Package)
#   or .nx (NX archive) file. Eglantine can't open .nx, so those start in
#   Lichii when Eglantine is picked.
# The Switch 2 list in ES holds only your games: the emulators open from F1.
#
# Earlier versions kept each emulator's settings and data in ~/.config and
# ~/.local/share, and had "(emulator)" entries in the Switch 2 list: the
# installer moves the folders (extra/eglantine_config.py --setup) and removes
# the entries.
#
# Batocera 44 replaced configgen/emulatorlauncher with batocera-launch, which
# finds emulators through Python entry points, so the installer reads the
# Batocera version and installs the matching launcher.
# Orchid, a third emulator earlier versions installed, is gone from GitHub: the
# installer removes it (its saves and settings are kept) and moves games set to
# it to Lichii.
# Optional: EGLANTINE_URL, LICHII_URL=<direct .AppImage link> to install a
# specific build of one of them.

# Variables
install_dir="/userdata/system/add-ons/eglantine"
es_config_dir="/userdata/system/configs/emulationstation"
rom_dir="/userdata/roms/switch2"
batocera_conf="/userdata/system/batocera.conf"
# Python's per-user site-packages, as seen by EmulationStation (HOME=/userdata/system)
user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())')
base_url="${SWITCH2_BASE_URL:-https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/eglantine}"
app_url="${BUA_APP_URL:-https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/app}"
# Switch 2 logo from Batocera's own theme (Carbon), which has it since after
# Batocera 44: linked at a fixed commit, not copied here
logo_url="https://raw.githubusercontent.com/fabricecaruso/es-theme-carbon/65bbd5a0fc8bb7c65de029a7f676635c2caaebd3/art/logos/switch2.svg"

# The emulators: id, name, GitHub repo, and the name of its Linux x86_64
# AppImage in a release (a regular expression)
EMULATORS=(eglantine lichii)
declare -A NAME=([eglantine]="Eglantine" [lichii]="Lichii")
declare -A REPO=([eglantine]="Eglantine-Community/Eglantine" [lichii]="zortos293/Lichii")
declare -A ASSET=(
    [eglantine]='eglantine[^/"]*linux-x86_64\.AppImage'   # the version is in the name since 1.2.0
    [lichii]='lichii-linux-x86_64\.AppImage'
)
declare -A URL_OVERRIDE=([eglantine]="${EGLANTINE_URL:-}" [lichii]="${LICHII_URL:-}")

fail() {
    echo "$1"
    rm -f "$install_dir"/*.AppImage.tmp
    exit 1
}

# fetch <address> <file>: download with retries (GitHub drops a connection now
# and then); the file is only replaced by a complete download
fetch() {
    # Made first: some of the add-on's files are empty
    : > "$2.tmp" && curl -fsSL --retry 3 --retry-all-errors -o "$2.tmp" "$1" && mv -f "$2.tmp" "$2" && return 0
    rm -f "$2.tmp"
    return 1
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

# latest_appimage <id>: the download link of the emulator's Linux AppImage in
# its latest release. Read from GitHub's web pages, not its API (60 requests
# an hour without a token, shared by everyone behind the same address).
latest_appimage() {
    local id="$1" repo latest tag path
    latest=$(curl -fsSLI -o /dev/null -w '%{url_effective}' "https://github.com/${REPO[$1]}/releases/latest")
    tag=$(echo "$latest" | sed -n 's|.*/releases/tag/||p')
    # The repo the redirect ends at (GitHub follows a repo that has moved)
    repo=$(echo "$latest" | sed -n 's|^https://github.com/\([^/]*/[^/]*\)/releases/tag/.*|\1|p')
    [ -n "$tag" ] && [ -n "$repo" ] || return 1
    path=$(curl -fsSL "https://github.com/$repo/releases/expanded_assets/$tag" \
        | grep -oE "/$repo/releases/download/[^\"]*/${ASSET[$id]}\"" | head -n1 | tr -d '"')
    [ -n "$path" ] || return 1
    echo "https://github.com$path"
}

# install_appimage <id>: download the latest AppImage unless it is the one
# installed, keeping the one installed until the new one is complete
install_appimage() {
    local id="$1" url version file="$install_dir/$1.AppImage"
    url="${URL_OVERRIDE[$id]}"
    [ -n "$url" ] || url=$(latest_appimage "$id")
    if [ -z "$url" ]; then
        echo "Could not find ${NAME[$id]}'s latest Linux AppImage on github.com/${REPO[$id]}."
        return 1
    fi
    # The release's tag and file name tell the builds apart (earlier versions
    # wrote the file name only)
    version=$(echo "$url" | sed -n 's|.*/releases/download/||p')
    [ -n "$version" ] || version=$(basename "$url")
    if [ -x "$file" ] && [ "$(cat "$install_dir/$id.version" 2>/dev/null)" = "$version" ]; then
        echo "${NAME[$id]} $version is already installed."
        return 0
    fi
    echo "Downloading ${NAME[$id]}: $version..."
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
    pkill -f "$file" >/dev/null 2>&1
    mv -f "$file.tmp" "$file"
    echo "$version" > "$install_dir/$id.version"
}

# app_icon <id>: the emulator's icon, for F1 > Applications: the AppImage's
# .DirIcon (often a link to a link to the file), else its top-level .png
app_icon() {
    local id="$1" tmp icon n
    [ -s "$install_dir/$id.png" ] && [ "$install_dir/$id.png" -nt "$install_dir/$id.AppImage" ] && return 0
    tmp=$(mktemp -d)
    icon=".DirIcon"
    for n in 1 2 3 4; do
        (cd "$tmp" && "$install_dir/$id.AppImage" --appimage-extract "$icon" >/dev/null 2>&1)
        [ -L "$tmp/squashfs-root/$icon" ] || break
        icon=$(readlink "$tmp/squashfs-root/$icon")
    done
    if [ ! -f "$tmp/squashfs-root/$icon" ]; then
        (cd "$tmp" && "$install_dir/$id.AppImage" --appimage-extract "*.png" >/dev/null 2>&1)
        icon=$(cd "$tmp/squashfs-root" 2>/dev/null && ls *.png 2>/dev/null | head -n1)
        icon="${icon:-none}"
        [ -L "$tmp/squashfs-root/$icon" ] && {
            icon=$(readlink "$tmp/squashfs-root/$icon")
            (cd "$tmp" && "$install_dir/$id.AppImage" --appimage-extract "$icon" >/dev/null 2>&1)
        }
    fi
    [ -f "$tmp/squashfs-root/$icon" ] && cp -f "$tmp/squashfs-root/$icon" "$install_dir/$id.png"
    rm -rf "$tmp"
}

# Team Pixel Nostalgia's RGS build comes with Switch 2 of its own: installing
# this add-on over it would replace RGS's Switch 2 system in EmulationStation
if [ -f /userdata/system/rgs.version ]; then
    msg="Team Pixn comes with Switch 2. This add-on isn't needed and was not installed."
    echo "$msg"
    { dialog --title "Switch 2" --msgbox "$msg" 7 60 </dev/tty >/dev/tty && clear >/dev/tty; } 2>/dev/null
    exit 0
fi

if [ "$(uname -m)" != "x86_64" ]; then
    fail "The Switch 2 emulators only have x86_64 Linux builds. This machine is $(uname -m)."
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

# BUA's helpers, for the boot script and the old list entries
helpers="$(curl -fsSL --retry 3 --retry-all-errors "$app_url/bua_uninstall_helpers.sh")" \
    || fail "Could not download BUA's helpers. Check the internet connection and try again."
eval "$helpers"

mkdir -p "$install_dir"

# The emulators first: if none can be downloaded, nothing else changes
installed=()
for id in "${EMULATORS[@]}"; do
    if install_appimage "$id"; then
        installed+=("$id")
    elif [ -x "$install_dir/$id.AppImage" ] && [ -f "$install_dir/$id.version" ]; then
        echo "Keeping the ${NAME[$id]} already installed ($(cat "$install_dir/$id.version"))."
        installed+=("$id")
    fi
done
[ ${#installed[@]} -gt 0 ] || fail "None of the Switch 2 emulators could be downloaded. Check the internet connection and try again."

# The add-on's own files
echo "Downloading the add-on's files..."
tmp=$(mktemp -d)
for file in extra/eglantine_config.py extra/eglantine-launch.sh \
    extra/es_systems_switch2.cfg extra/es_features_switch2.cfg; do
    fetch "$base_url/$file" "$tmp/$(basename "$file")" && [ -s "$tmp/$(basename "$file")" ] \
        || { rm -rf "$tmp"; fail "Failed to download $file."; }
done
install -m 755 "$tmp/eglantine_config.py" "$tmp/eglantine-launch.sh" "$install_dir/"
mkdir -p "$es_config_dir"
install -m 644 "$tmp/es_systems_switch2.cfg" "$tmp/es_features_switch2.cfg" "$es_config_dir/"
rm -rf "$tmp"
if [ "$launcher" = "batocera-launch" ]; then
    sed -i 's|<command>emulatorlauncher |<command>batocera-launch |' "$es_config_dir/es_systems_switch2.cfg"
fi

# The launchers for this Batocera
if [ "$launcher" = "batocera-launch" ]; then
    # A package plus the dist-info that registers it as the "eglantine" and
    # "lichii" emulators
    echo "Installing the batocera-launch emulators..."
    plugin_dir="$user_site/batocera_launch_eglantine"
    dist_info="$user_site/batocera_launch_eglantine-1.0.dist-info"
    mkdir -p "$plugin_dir" "$dist_info"
    fetch "$base_url/launch/batocera_launch_eglantine/__init__.py" "$plugin_dir/__init__.py" \
        || fail "Failed to download the batocera-launch emulators."
    printf 'Metadata-Version: 2.1\nName: batocera-launch-eglantine\nVersion: 1.0\n' > "$dist_info/METADATA"
    printf '[batocera_launch.emulators]\neglantine = batocera_launch_eglantine:Eglantine\nlichii = batocera_launch_eglantine:Lichii\n' \
        > "$dist_info/entry_points.txt"
    rm -rf "$install_dir/generator"
else
    echo "Installing the generators..."
    # BUA's Python hook lets emulatorlauncher find add-ons' generators
    if [ ! -f "$user_site/usercustomize.py" ]; then
        mkdir -p "$user_site"
        fetch "$app_url/usercustomize.py" "$user_site/usercustomize.py" \
            || fail "Failed to download BUA's Python hook."
    fi
    for id in "${EMULATORS[@]}"; do
        mkdir -p "$install_dir/generator/$id"
        fetch "$base_url/generator/$id/__init__.py" "$install_dir/generator/$id/__init__.py" \
            && fetch "$base_url/generator/$id/${id}Generator.py" "$install_dir/generator/$id/${id}Generator.py" \
            || fail "Failed to download the ${NAME[$id]} generator."
    done
fi

# Earlier versions' "(emulator)" entries in the Switch 2 list and their
# F1 > Applications entries (kept in configs/eglantine, which is now
# Eglantine's settings folder), with their restore at boot
old_dir="/userdata/system/configs/eglantine"
old_restore="$old_dir/restore_desktop_entry.sh"
for id in "${EMULATORS[@]}"; do
    name="${NAME[$id]}"
    [ -f "$rom_dir/$name.sw2" ] && bua_remove_game "$rom_dir/$name.sw2" "$id.png"
    bua_remove_desktop_entry "$name.desktop" "$old_dir/$name.desktop"
done
bua_remove_boot_line "$old_restore"
rm -f "$old_restore" "$install_dir/eglantine-settings.py" "$install_dir/settings-state.json"

# Orchid (gone from GitHub): its program, launcher and F1 entry go; its saves
# and settings stay. Games or the system set to it start in Lichii.
pkill -f "$install_dir/orchid.AppImage" >/dev/null 2>&1
rm -rf "$install_dir"/orchid.* "$install_dir/generator/orchid" \
    "$install_dir/desktop/switch2-orchid.desktop" "$install_dir/settings-state-orchid.json"
bua_remove_desktop_entry switch2-orchid.desktop
[ -f "$batocera_conf" ] && sed -i -E 's/^(switch2(\[[^]]*\])?\.(emulator|core))=orchid$/\1=lichii/' "$batocera_conf"

# Folders: what earlier versions left is moved into place (renames, never
# replacing a file)
python3 "$install_dir/eglantine_config.py" --setup || fail "Could not set up the emulators' folders."

# Each emulator's own window, in F1 > Applications: started through the
# launcher with the rom "config", as Batocera's own F1 entries do, so it gets
# the same folders and settings as the games. /usr/share/applications is reset
# at boot, so a copy is kept with the add-on and put back by custom.sh.
cat > "$install_dir/switch2-config.sh" <<CONFIG
#!/bin/bash
[ -n "\$DISPLAY" ] || export DISPLAY=\$(getLocalXDisplay)
exec $launcher -system switch2 -rom config -emulator "\$1"
CONFIG
chmod +x "$install_dir/switch2-config.sh"
desktop_dir="/usr/share/applications"
persistent_dir="$install_dir/desktop"
restore_script="$install_dir/restore-desktop.sh"
mkdir -p "$persistent_dir"
for id in "${EMULATORS[@]}"; do
    file="switch2-$id.desktop"
    if [ ! -x "$install_dir/$id.AppImage" ]; then
        rm -f "$persistent_dir/$file" "$desktop_dir/$file"
        continue
    fi
    app_icon "$id"
    cat > "$persistent_dir/$file" <<DESKTOP
[Desktop Entry]
Version=1.0
Type=Application
Name=${NAME[$id]} (Switch 2)
Comment=Settings, controllers, keys and firmware for the Switch 2 games
Exec=$install_dir/switch2-config.sh $id
Icon=$install_dir/$id.png
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
    chmod +x "$persistent_dir/$file"
    install -m 755 "$persistent_dir/$file" "$desktop_dir/"
done
cat > "$restore_script" <<RESTORE
#!/bin/bash
# Puts the Switch 2 emulators' F1 > Applications entries back after a reboot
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

# The games folder (it may be a link to another drive, which can be unplugged)
[ -L "$rom_dir" ] || mkdir -p "$rom_dir"
if [ -d "$rom_dir" ]; then
    cat > "$rom_dir/_info.txt" <<'EOF'
Nintendo Switch 2 games for Eglantine and Lichii.

Put each game's dump in its own folder ending in .sw2, for example:
  Mario Kart World.sw2/base/exefs/main
  Mario Kart World.sw2/base/romfs/...

.nup (NX Package: the game with its updates and DLC) and .nx (NX archive)
files go here as they are, for example:
  Mario Kart World.nup
  Mario Kart World.nx
Eglantine can't open .nx files: set to Eglantine, they start in Lichii.

Eglantine runs games by default. To use Lichii for a game, pick it under
Emulator in the game's settings (or in the Switch 2 system settings for
every game).

Keys and firmware (shared by both): /userdata/bios/switch2. Set them up
in any of the emulators' own windows, in F1 > Applications.
Saves (shared too): /userdata/saves/switch2/user/save

What you change in an emulator's own window is what your games use; the
controllers come from EmulationStation until you change them there.
EOF
    # Switch 2 logo for themes without one: ES reads theme.xml in the ROM
    # folder on top of the chosen theme. theme.xml goes last, so a failed
    # download only means no logo.
    mkdir -p "$rom_dir/images"
    if ! fetch "$logo_url" "$rom_dir/images/switch2-logo.svg" \
        || ! fetch "$base_url/extra/theme.xml" "$rom_dir/theme.xml"; then
        echo "Could not download the Switch 2 logo; the system may show its name instead."
    fi
fi

# Batocera has no Switch 2 emulator of its own to default to: Eglantine,
# unless another one is picked. No bezels for Switch 2.
case "$(grep -E '^switch2\.emulator=' "$batocera_conf" 2>/dev/null | cut -d= -f2)" in
    eglantine|lichii) ;;
    *) set_conf switch2.emulator eglantine; set_conf switch2.core eglantine ;;
esac
grep -q '^switch2\.bezel=' "$batocera_conf" 2>/dev/null || set_conf switch2.bezel none

# Finish
echo
for id in "${EMULATORS[@]}"; do
    if [ -f "$install_dir/$id.version" ]; then
        echo "${NAME[$id]}: $(cat "$install_dir/$id.version")"
    else
        echo "${NAME[$id]}: not installed (the download failed; run the installer again to retry)"
    fi
done
echo "Installation complete. Put your Switch 2 games in $rom_dir: a folder per"
echo "game named <Game>.sw2, or .nup / .nx files. Set up the keys and firmware in"
echo "any of the emulators' own windows, in F1 > Applications."
echo "If a game exits right away, check /userdata/system/logs/eglantine.log"
killall -9 emulationstation
exit 0
