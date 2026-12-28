#!/bin/bash
# Installer for Open Arcade Loader, which plays PC-based arcade games (Taito
# Type X, NESiCAxLive, Sega RingEdge / Nu / ALLS, Konami, Raw Thrills,
# Lindbergh...) from their original dumps. Developed by aderumier
# (https://github.com/aderumier) of Team Pixel Nostalgia. GPL-3.0:
# https://github.com/openarcadeloader/openarcadeloader
# x86_64 only. No games are included or downloaded.
#
# It is a batocera-launch emulator on Batocera 44 and later (launch/) and a
# configgen generator on 43 and earlier (generator/). Each arcade system gets
# its own entry in EmulationStation; Lindbergh keeps Batocera's own loader as
# its default and gets this one as a second choice (extra/es_systems.py).
#
# The first install downloads the project's full package (about 790 MB, with
# the GE-Proton it runs Windows games in and ready-made Wine prefixes, all
# kept in this add-on's folder). Updates download the small package (55 MB)
# and keep the Wine prefixes, the control settings and the games' saves.

APPNAME="Open Arcade Loader"
REPO="openarcadeloader/openarcadeloader"
install_dir="/userdata/system/add-ons/openarcadeloader"
config_dir="/userdata/system/configs/openarcadeloader"
es_config_dir="/userdata/system/configs/emulationstation"
es_state="$install_dir/es_systems.state"
log_file="/userdata/system/logs/openarcadeloader-install.log"
tmp_dir="$install_dir/.install"
# Python's per-user site-packages, as seen by EmulationStation (HOME=/userdata/system)
user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())')
base_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/openarcadeloader"
bua_url="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/app"

fail() {
    rm -rf "${tmp_dir:?}"
    echo "$1"
    dialog --title "$APPNAME" --msgbox "$1" 12 64
    exit 1
}

download() {   # url, destination
    curl -fL --progress-bar --retry 3 -o "$2.tmp" "$1" && mv -f "$2.tmp" "$2"
}

[ "$(uname -m)" = x86_64 ] || fail "$APPNAME runs on x86_64 PCs only. This machine is $(uname -m)."
[ ! -e /userdata/system/rgs.version ] || fail "This is Team Pixel Nostalgia's build, which comes with its own arcade loader. $APPNAME was not installed."
for tool in curl jq tar sha256sum ldd; do
    command -v "$tool" >/dev/null || fail "$APPNAME can't be installed: '$tool' is missing on this Batocera."
done

# Pick the launcher by Batocera version. -I keeps the per-user folders and the
# current directory out, so only the system's own packages count.
batocera_version=$(batocera-version 2>/dev/null)
major=$(echo "$batocera_version" | grep -o '^[0-9]*')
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
echo "Batocera $major, launcher: $launcher"

pgrep -x arcade-loader >/dev/null && fail "$APPNAME is running. Close it, then install again."

mkdir -p "$install_dir" "$config_dir" "$es_config_dir" "${log_file%/*}"
rm -rf "${tmp_dir:?}"
mkdir -p "$tmp_dir"
trap 'rm -rf "${tmp_dir:?}"' EXIT

# Wine prefixes are full of symbolic links
ln -s test "$tmp_dir/link" 2>/dev/null \
    || fail "$APPNAME needs a userdata drive that supports symbolic links (ext4 or btrfs). This one doesn't."

# Latest release
echo "Finding the latest $APPNAME release..."
release=$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest") \
    || fail "Could not reach GitHub to find the latest $APPNAME release."
release_tag=$(echo "$release" | jq -r '.tag_name // empty')
asset_url() {
    echo "$release" | jq -r --arg name "$1" '.assets[] | select(.name == $name) | .browser_download_url'
}
small_url=$(asset_url open-arcade-loader.tar.gz)
full_url=$(asset_url open-arcade-loader-linux-full.tar.zst)
[ -n "$release_tag" ] && [ -n "$small_url" ] || fail "The latest $APPNAME release has no Linux package."

# The full package only when its Wine files aren't here yet
url="$small_url"; need_gb=3
if [ ! -f "$install_dir/.wine-installed" ]; then
    need_gb=10
    if [ -n "$full_url" ] && command -v zstd >/dev/null; then
        url="$full_url"
    fi
fi
free_gb=$(df -Pk "$install_dir" | awk 'NR==2 {print int($4 / 1048576)}')
[ "$free_gb" -ge "$need_gb" ] || fail "$APPNAME needs $need_gb GB free on the userdata drive. There are $free_gb GB."

echo "Downloading $APPNAME $release_tag..."
archive="$tmp_dir/${url##*/}"
download "$url" "$archive" || fail "Failed to download $APPNAME."
download "$url.sha256" "$archive.sha256" || fail "Failed to download $APPNAME's checksum."
( cd "$tmp_dir" && sha256sum -c "${archive##*/}.sha256" ) || fail "The $APPNAME download is damaged. Try again."

echo "Unpacking (the first install takes a few minutes)..."
case "$archive" in
    *.zst) zstd -dc --long=27 "$archive" | tar -xf - -C "$tmp_dir"; result=("${PIPESTATUS[@]}") ;;
    *)     tar -xzf "$archive" -C "$tmp_dir"; result=($?) ;;
esac
for rc in "${result[@]}"; do [ "$rc" = 0 ] || fail "Failed to unpack $APPNAME."; done
rm -f "$archive"
new="$tmp_dir/openarcadeloader"
for f in arcade-loader launcher.yaml payloads systemprofiles linuxloader/linuxloader; do
    [ -e "$new/$f" ] || fail "The $APPNAME download doesn't look right ($f is missing)."
done
# The full package brings its own SDL3 for desktops; Batocera's is used instead
rm -rf "${new:?}/lib"
chmod a+x "$new/arcade-loader" "$new/linuxloader/linuxloader"
missing=$(ldd "$new/arcade-loader" 2>&1 | grep "not found")
[ -z "$missing" ] || fail "$APPNAME can't run on Batocera $major: $missing"

# Everything this add-on needs from BUA, before anything is replaced
echo "Downloading the $launcher files..."
mkdir -p "$tmp_dir/bua"
files="extra/common.py extra/es_systems.py extra/es_features_openarcadeloader.cfg extra/openarcadeloader-logo.png"
if [ "$launcher" = "batocera-launch" ]; then
    code="launch/batocera_launch_openarcadeloader/__init__.py"
else
    code="generator/openarcadeloader/openarcadeloaderGenerator.py"
fi
for f in $files "$code"; do
    download "$base_url/$f" "$tmp_dir/bua/${f##*/}" || fail "Failed to download ${f##*/}."
done
if [ "$launcher" = "emulatorlauncher" ] && [ ! -f "$user_site/usercustomize.py" ]; then
    # BUA's Python hook adds add-ons/*/generator to configgen's generators
    mkdir -p "$user_site"
    download "$bua_url/usercustomize.py" "$user_site/usercustomize.py" || fail "Failed to download the BUA Python hook."
fi

# Machine settings: the project's own for Batocera (from the small package or,
# with the full one, which has the desktop's, from its source at this release),
# with the Wine runner in this add-on's folder instead of a separate download.
if [ "$url" = "$full_url" ]; then
    download "https://raw.githubusercontent.com/$REPO/$release_tag/tools/batocera/launcher-openarcadeloader.yaml" \
        "$new/launcher.yaml" || fail "Failed to download $APPNAME's Batocera settings."
fi
sed -i -e '/^runner:/d' -e 's|^runners_dir:.*|runners_dir: wine-runners|' \
    -e 's|^runner_install:.*|runner_install: true|' "$new/launcher.yaml"
grep -q '^runners_dir: wine-runners$' "$new/launcher.yaml" && grep -q '^runner_install: true$' "$new/launcher.yaml" \
    || fail "$APPNAME $release_tag has settings this installer doesn't know. Please report it to BUA."

echo "Installing..."
for f in arcade-loader payloads systemprofiles linuxloader squashfs-mount VERSION; do
    [ -e "$new/$f" ] || continue
    rm -rf "${install_dir:?}/${f:?}"
    mv "$new/$f" "$install_dir/$f" || fail "Failed to install $APPNAME ($f)."
done
# Settings the user changed are kept
if [ ! -f "$install_dir/launcher.yaml" ] || cmp -s "$install_dir/launcher.yaml" "$install_dir/.launcher.yaml.installed"; then
    cp "$new/launcher.yaml" "$install_dir/launcher.yaml"
fi
cp "$new/launcher.yaml" "$install_dir/.launcher.yaml.installed"
mkdir -p "$install_dir/wine-runners" "$install_dir/wine-prefix" "$install_dir/extra"
if [ -d "$new/wine-prefix" ]; then
    for dir in wine-runners wine-prefix; do
        for part in "$new/$dir"/*; do
            rm -rf "${install_dir:?}/${dir:?}/${part##*/}"
            mv "$part" "$install_dir/$dir/" || fail "Failed to install the Wine files."
        done
    done
fi

# The Wine runner this release wants: already there after the full package,
# downloaded (about 600 MB) when a release moves to a newer one.
echo "Checking the Wine runner..."
runner=$(cd "$install_dir" && XDG_CACHE_HOME="$install_dir/cache" \
    ./arcade-loader install-runner puzzle-bobble --root "$install_dir" 2>"$log_file" | tail -n 1)
if [ -n "$runner" ] && [ -x "$runner/bin/wine" ]; then
    # Drop the runner of the previous release
    old=$(cat "$install_dir/.wine-installed" 2>/dev/null)
    old_name=$(basename "${old%/files}")
    if [ -n "$old" ] && [ "$old" != "$runner" ] && [ -d "$install_dir/wine-runners/$old_name" ]; then
        rm -rf "${install_dir:?}/wine-runners/${old_name:?}"
    fi
    echo "$runner" > "$install_dir/.wine-installed"
else
    cat "$log_file"
    fail "Could not set up the Wine runner for $APPNAME. Details: $log_file"
fi

if [ "$launcher" = "batocera-launch" ]; then
    # A package plus the dist-info that registers it as an emulator
    code_dir="$user_site/batocera_launch_openarcadeloader"
    dist_info="$user_site/batocera_launch_openarcadeloader-1.0.dist-info"
    mkdir -p "$code_dir" "$dist_info"
    printf 'Metadata-Version: 2.1\nName: batocera-launch-openarcadeloader\nVersion: 1.0\n' > "$dist_info/METADATA"
    printf '[batocera_launch.emulators]\nopenarcadeloader = batocera_launch_openarcadeloader:OpenArcadeLoader\n' \
        > "$dist_info/entry_points.txt"
    # Left from before an update to Batocera 44
    rm -rf "${install_dir:?}/generator"
else
    code_dir="$install_dir/generator/openarcadeloader"
    mkdir -p "$code_dir"
    : > "$code_dir/__init__.py"
fi
cp "$tmp_dir/bua/${code##*/}" "$tmp_dir/bua/common.py" "$code_dir/" || fail "Failed to install the $launcher files."

echo "Adding the arcade systems to EmulationStation..."
cp "$tmp_dir/bua/es_systems.py" "$install_dir/extra/"
cp "$tmp_dir/bua/openarcadeloader-logo.png" "$install_dir/extra/icon.png"
cp "$tmp_dir/bua/es_features_openarcadeloader.cfg" "$es_config_dir/"
python3 "$install_dir/extra/es_systems.py" install "$es_state" \
    || fail "Failed to add $APPNAME to EmulationStation's systems."

# The loader's own window (F1 > Applications): controls, wheel calibration and
# player order. Started through Batocera's launcher, for the same controller
# mappings as in games (with a system every Batocera has).
cat <<GUI > "$install_dir/gui.sh"
#!/bin/bash
launcher=\$(command -v batocera-launch || command -v emulatorlauncher)
exec "\$launcher" -system lindbergh -emulator openarcadeloader -core openarcadeloader -rom config \\
    > /userdata/system/logs/openarcadeloader-gui.log 2>&1
GUI
chmod a+x "$install_dir/gui.sh"
desktop="$config_dir/openarcadeloader.desktop"
cat <<DESKTOP > "$desktop"
[Desktop Entry]
Version=1.0
Type=Application
Name=Open Arcade Loader
Comment=Controls, wheels and options of the PC arcade games
Exec=$install_dir/gui.sh
Icon=$install_dir/extra/icon.png
Terminal=false
Categories=Game;batocera.linux;
DESKTOP
cp -f "$desktop" /usr/share/applications/openarcadeloader.desktop

# /usr is reset at every boot
restore_script="$config_dir/restore_desktop_entry.sh"
cat <<RESTORE > "$restore_script"
#!/bin/bash
[ -f "$desktop" ] && cp -f "$desktop" /usr/share/applications/openarcadeloader.desktop
RESTORE
chmod a+x "$restore_script"
custom_sh="/userdata/system/custom.sh"
line="bash \"$restore_script\" &"
[ -f "$custom_sh" ] || echo "#!/bin/bash" > "$custom_sh"
grep -qxF "$line" "$custom_sh" || echo "$line" >> "$custom_sh"
chmod a+x "$custom_sh"

# Tell BUA's Updater which release was installed (only when BUA runs this
# installer with its updater package; otherwise bua_register isn't defined).
if declare -F bua_register >/dev/null 2>&1; then
    bua_register "$release_tag" "github_release" "openarcadeloader" "openarcadeloader" "custom" "" "" "" "$release_tag"
fi

echo ""
echo "$APPNAME $release_tag is installed."
echo "Developed by aderumier of Team Pixel Nostalgia: https://github.com/$REPO"
echo "Put your games in the arcade systems' folders in /userdata/roms (typex,"
echo "nesicax, segare, rawthrills, arcadepc...). A system shows up once it has a game."
echo "Lindbergh games: choose it in Advanced Settings > Emulator."

# EmulationStation reads its systems and options only at start
killall -9 emulationstation 2>/dev/null
exit 0
