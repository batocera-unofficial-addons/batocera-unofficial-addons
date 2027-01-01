#!/bin/bash
# BUA - Emuendo
# Private online play for the Switch games you own, with friends and family (Mario Kart 8 Deluxe,
# Super Smash Bros. Ultimate, Splatoon 2), through an invite-only Emuendo server.
#
# Adds the Switch emulator "Emuendo: NetPlay" next to the Switch add-on's Eden and Ryujinx, chosen per
# game in its Advanced options > Emulator. It runs its own Ryujinx (Ryujinx 1.10.7 from Nextendo,
# unmodified) from /userdata/system/add-ons/emuendo, with its own settings in
# /userdata/system/configs/emuendo. The saves, installed firmware, updates and DLC (and the keys) are
# shared with the Switch add-on's Ryujinx, and at every game Emuendo takes that Ryujinx's users and
# controls, so a game plays the same with both. The Switch add-on's Ryujinx stays as it is.
# While a game runs, Emuendo puts the server's line in /etc/hosts and runs a small helper that answers
# Mario Kart's second network check on this machine (it opens no ports). Both stop with the game.
# The setup is in Ports > Emuendo: request an invite or enter your code, played with a controller in
# Google Chrome (installed first if needed). The Emuendo server only handles the invite and the game's
# network traffic: it never sends code to run.
#
# Needs the Switch add-on (Switch in BUA). Batocera 43 and earlier use the configgen generator,
# 44 and later the batocera-launch emulator.
# EMUENDO_SRC=<URL of this add-on's folder> installs the add-on's files from somewhere else (for testing
# a branch).

APPNAME="Emuendo"
APP_DIR="/userdata/system/add-ons/emuendo"
SWITCH_DIR="/userdata/system/add-ons/switch"
ES_SYSTEMS="/userdata/system/configs/emulationstation/es_systems_switch.cfg"
CHROME="/userdata/system/add-ons/google-chrome/GoogleChrome.AppImage"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
BASE_URL="${EMUENDO_SRC:-$BUA_RAW/emuendo}"
CHROME_INSTALLER_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/chrome/chrome.sh"
PORTS_DIR="/userdata/roms/ports"
PORT_SCRIPT="$PORTS_DIR/Emuendo.sh"
GAMELIST="$PORTS_DIR/gamelist.xml"
CUSTOM_SH="/userdata/system/custom.sh"
BOOT_LINE="python3 \"/userdata/system/add-ons/emuendo/emuendo_launch.py\" --boot &"
WORK_DIR="/userdata/system/.emuendo-install-tmp"

# The Emuendo Ryujinx build: the Ryujinx 1.10.7 release from Nextendo's Ryujinx fork, unmodified, kept
# as a release of klova5/emuendo-ryujinx (MIT, with Ryujinx's license). Fixed version, checked by SHA256.
BUILD_VERSION="1.10.7"
BUILD_URL="https://github.com/klova5/emuendo-ryujinx/releases/download/1.10.7/emuendo-ryujinx-1.10.7-linux-x64.tar.gz"
BUILD_SHA256="b4b6fc1c64ee4dfe973bb5b045518985c2867bf5c7a5e5d4102d22c86c68a85c"

echo "## BUA - $APPNAME"

fail() {
    echo "$1"
    rm -rf "$WORK_DIR"
    dialog --title "$APPNAME" --msgbox "$1" 10 64
    exit 1
}

if [ "$(uname -m)" != "x86_64" ]; then
    fail "Emuendo needs Batocera on a PC (x86_64): its Ryujinx build is only made for x86_64."
fi

for tool in curl python3 sha256sum tar xmlstarlet; do
    command -v "$tool" >/dev/null 2>&1 || fail "Emuendo can't be installed: $tool is missing on this Batocera."
done

# Emuendo runs the Switch add-on's games, settings and controller setup
if [ ! -f "$SWITCH_DIR/switch_config.py" ] || [ ! -f "$SWITCH_DIR/as-user.py" ] || [ ! -f "$ES_SYSTEMS" ]; then
    fail "Emuendo needs the Switch add-on. Install Switch from BUA first, then install Emuendo again."
fi

# Pick the launcher by Batocera version: 44 and later use batocera-launch, 43 and earlier configgen's
# emulatorlauncher.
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
python3 -I -c "import $package" 2>/dev/null \
    || fail "Batocera $major should have $launcher, but $package is missing. Emuendo was not installed."
# Python's per-user site-packages, as seen by EmulationStation (HOME=/userdata/system)
user_site=$(HOME=/userdata/system python3 -c 'import site; print(site.getusersitepackages())')

# The setup runs in Google Chrome on the TV
if [ ! -x "$CHROME" ]; then
    dialog --title "Install $APPNAME" --yesno "Emuendo's setup runs in Google Chrome, which isn't installed yet.\n\nInstall Google Chrome now?" 10 56 \
        || fail "Installation canceled."
    clear
    echo "Installing Google Chrome..."
    curl -fsSL "$CHROME_INSTALLER_URL" | bash
    [ -x "$CHROME" ] || fail "Google Chrome could not be installed, so Emuendo can't be set up."
fi

# Everything is downloaded and checked first, so a failed download leaves a working install as it was
rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR/files"
echo "Downloading the Emuendo Ryujinx build $BUILD_VERSION..."
curl -fL --progress-bar -o "$WORK_DIR/build.tar.gz" "$BUILD_URL" \
    || fail "Could not download the Emuendo Ryujinx build ($BUILD_URL)."
echo "$BUILD_SHA256  $WORK_DIR/build.tar.gz" | sha256sum -c --status \
    || fail "The downloaded Emuendo Ryujinx build is not the expected file (SHA256 mismatch). Nothing was installed."
mkdir -p "$WORK_DIR/build"
tar -xzf "$WORK_DIR/build.tar.gz" -C "$WORK_DIR/build" \
    || fail "Could not unpack the Emuendo Ryujinx build."
[ -f "$WORK_DIR/build/ryujinx-extracted/Ryujinx" ] \
    || fail "The Emuendo Ryujinx build has no Ryujinx program in it."

echo "Downloading Emuendo..."
for f in extra/Emuendo-Setup.py extra/emuendo_launch.py extra/local_nat.py extra/Emuendo.sh.keys extra/Emuendo.keys extra/emuendo-logo.png \
         generator/Emuendo/__init__.py generator/Emuendo/EmuendoGenerator.py launch/batocera_launch_emuendo/__init__.py; do
    mkdir -p "$WORK_DIR/files/$(dirname "$f")"
    curl -fsSL -o "$WORK_DIR/files/$f" "$BASE_URL/$f" || fail "Could not download $f."
done
for f in extra/Emuendo-Setup.py extra/emuendo_launch.py extra/local_nat.py; do
    python3 -m py_compile "$WORK_DIR/files/$f" 2>/dev/null || fail "The downloaded $f is broken. Nothing was installed."
done

# An earlier Emuendo setup (before the add-on had its own emulator): keep its invite, remove the rest
python3 "$WORK_DIR/files/extra/emuendo_launch.py" --migrate
if grep -q "services/emuendo_localnat" "$CUSTOM_SH" 2>/dev/null; then
    helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" && eval "${helpers}" \
        && bua_remove_boot_line "services/emuendo_localnat"
fi

# The program files. Emuendo's settings and the invite are kept.
echo "Installing..."
pkill -f "$APP_DIR/ryujinx/Ryujinx" 2>/dev/null
mkdir -p "$APP_DIR"
rm -rf "$APP_DIR/ryujinx"
mv "$WORK_DIR/build/ryujinx-extracted" "$APP_DIR/ryujinx"
chmod a+x "$APP_DIR/ryujinx/Ryujinx"
echo "$BUILD_VERSION" > "$APP_DIR/ryujinx/emuendo-build.txt"
for f in Emuendo-Setup.py emuendo_launch.py local_nat.py; do
    install -m 755 "$WORK_DIR/files/extra/$f" "$APP_DIR/$f"
done

# The launcher for this Batocera
if [ "$launcher" = "batocera-launch" ]; then
    # A package plus the dist-info that registers it as the "Emuendo" emulator
    plugin_dir="$user_site/batocera_launch_emuendo"
    dist_info="$user_site/batocera_launch_emuendo-1.0.dist-info"
    mkdir -p "$plugin_dir" "$dist_info"
    install -m 644 "$WORK_DIR/files/launch/batocera_launch_emuendo/__init__.py" "$plugin_dir/__init__.py"
    printf 'Metadata-Version: 2.1\nName: batocera-launch-emuendo\nVersion: 1.0\n' > "$dist_info/METADATA"
    printf '[batocera_launch.emulators]\nEmuendo = batocera_launch_emuendo:Emuendo\n' > "$dist_info/entry_points.txt"
    rm -rf "$APP_DIR/generator"
else
    # BUA's Python hook lets emulatorlauncher find add-ons' generators
    if [ ! -f "$user_site/usercustomize.py" ]; then
        mkdir -p "$user_site"
        curl -fsSL -o "$user_site/usercustomize.py" "$BUA_RAW/app/usercustomize.py" \
            || fail "Could not download BUA's Python hook (usercustomize.py)."
    fi
    mkdir -p "$APP_DIR/generator/Emuendo"
    install -m 644 "$WORK_DIR/files/generator/Emuendo/__init__.py" "$WORK_DIR/files/generator/Emuendo/EmuendoGenerator.py" \
        "$APP_DIR/generator/Emuendo/"
fi

# Emuendo in the Switch emulators. Reinstalling Switch replaces that file, so the boot line adds it back.
added=$(python3 "$APP_DIR/emuendo_launch.py" --add-emulator)
[ -n "$added" ] && echo "$added"
[ -f "$CUSTOM_SH" ] || echo "#!/bin/bash" > "$CUSTOM_SH"
grep -qxF "$BOOT_LINE" "$CUSTOM_SH" || echo "$BOOT_LINE" >> "$CUSTOM_SH"
chmod +x "$CUSTOM_SH"

# Ports > Emuendo: the setup, full screen in Chrome, played with a controller. It runs the installed copy.
mkdir -p "$PORTS_DIR/images"
cat > "$PORT_SCRIPT" <<'PORT'
#!/bin/bash
# Emuendo setup (BUA add-on). Close it with the setup's Close button, or Hotkey + Start.
export $(cat /proc/1/environ | tr '\0' '\n')
export DISPLAY=:0.0
APP_DIR="/userdata/system/add-ons/emuendo"
CHROME="/userdata/system/add-ons/google-chrome/GoogleChrome.AppImage"
LOG="/userdata/system/logs/emuendo.log"
mkdir -p /userdata/system/logs
exec >>"$LOG" 2>&1
echo "$(date): starting the Emuendo setup"
cd "$APP_DIR" && python3 "$APP_DIR/Emuendo-Setup.py" --kiosk "$CHROME"
echo "$(date): Emuendo setup closed"
PORT
chmod a+x "$PORT_SCRIPT"
install -m 644 "$WORK_DIR/files/extra/Emuendo.sh.keys" "$PORTS_DIR/Emuendo.sh.keys"
install -m 644 "$WORK_DIR/files/extra/emuendo-logo.png" "$PORTS_DIR/images/emuendo-logo.png"
# Hotkey + Start closes an Emuendo game with any player's controller. Batocera's hotkeys.keys has it
# for player 1 only, and a pad merging service can put the controller in use on another player.
# Batocera reads this file (named after the emulator) for Emuendo games only.
mkdir -p /userdata/system/configs/evmapy
install -m 644 "$WORK_DIR/files/extra/Emuendo.keys" /userdata/system/configs/evmapy/Emuendo.keys

# Ports list entry, only if it isn't there yet (EmulationStation keeps favorites and play counts in it).
# The picture is set as image and thumbnail: themes use one or the other.
[ -f "$GAMELIST" ] || printf '<?xml version="1.0"?>\n<gameList/>\n' > "$GAMELIST"
if ! xmlstarlet sel -t -v "/gameList/game[path='./Emuendo.sh']/path" "$GAMELIST" 2>/dev/null | grep -q .; then
    xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
      -s "/gameList/game[last()]" -t elem -n "path" -v "./Emuendo.sh" \
      -s "/gameList/game[last()]" -t elem -n "name" -v "Emuendo" \
      -s "/gameList/game[last()]" -t elem -n "desc" -v "Private online play for the Switch games you own, with friends and family: Mario Kart 8 Deluxe, Super Smash Bros. Ultimate and Splatoon 2. Request an invite or enter your invite code, then pick Emuendo as the game's emulator." \
      -s "/gameList/game[last()]" -t elem -n "image" -v "./images/emuendo-logo.png" \
      -s "/gameList/game[last()]" -t elem -n "thumbnail" -v "./images/emuendo-logo.png" \
      "$GAMELIST" > "$GAMELIST.tmp" && mv "$GAMELIST.tmp" "$GAMELIST"
fi

rm -rf "$WORK_DIR"

if declare -F bua_register >/dev/null 2>&1; then
    bua_register "$BUILD_VERSION" "github_release" "klova5" "emuendo-ryujinx" "custom" "" "" "" "$BUILD_VERSION"
fi

echo "Emuendo is installed. Open Ports > Emuendo to request an invite or enter your invite code."
echo "Then pick Emuendo: NetPlay as the emulator of your online games (the setup offers to do it)."
if [ -n "$added" ]; then
    # EmulationStation reads the Switch emulators only when it starts; BUA restarts it when it closes
    killall -9 emulationstation
else
    curl -s http://127.0.0.1:1234/reloadgames >/dev/null
fi
