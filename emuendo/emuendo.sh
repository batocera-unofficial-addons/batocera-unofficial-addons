#!/bin/bash
# BUA - Emuendo
# Private online play for the Switch games you own, with friends and family (Mario Kart 8 Deluxe,
# Super Smash Bros. Ultimate, Splatoon 2) on Ryujinx. Invite-only: the setup asks the Emuendo server
# for an invite, or takes the invite code you were given.
#
# Adds "Emuendo" to Ports. It opens the Emuendo setup wizard full screen in Google Chrome (installed
# first if needed), played with a controller. Each launch fetches the latest setup from the Emuendo
# server, and uses the copy saved here if the server can't be reached.

APPNAME="Emuendo"
SETUP_URL="https://emuendo.duckdns.org/setup"
APP_DIR="/userdata/system/add-ons/emuendo"
SETUP="$APP_DIR/Emuendo-Setup.py"
CHROME="/userdata/system/add-ons/google-chrome/GoogleChrome.AppImage"
CHROME_INSTALLER_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/chrome/chrome.sh"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/emuendo"
PORTS_DIR="/userdata/roms/ports"
PORT_SCRIPT="$PORTS_DIR/Emuendo.sh"
KEYS_PATH="$PORTS_DIR/Emuendo.sh.keys"
IMAGE="$PORTS_DIR/images/emuendo-logo.png"
GAMELIST="$PORTS_DIR/gamelist.xml"

echo "## BUA - $APPNAME"

if [ "$(uname -m)" != "x86_64" ]; then
    dialog --title "$APPNAME" --msgbox "Emuendo needs Batocera on a PC (x86_64): the Emuendo Ryujinx build is only made for x86_64." 8 64
    exit 1
fi

# The setup wizard runs in Google Chrome on the TV.
if [ ! -x "$CHROME" ]; then
    dialog --title "Install $APPNAME" --yesno "Emuendo's setup runs in Google Chrome, which isn't installed yet.\n\nInstall Google Chrome now?" 10 56 || {
        dialog --title "$APPNAME" --msgbox "Installation canceled." 7 40; exit 1; }
    clear
    echo "Installing Google Chrome..."
    curl -fsSL "$CHROME_INSTALLER_URL" | bash
    if [ ! -x "$CHROME" ]; then
        dialog --title "$APPNAME" --msgbox "Google Chrome could not be installed, so Emuendo can't be set up." 8 60
        exit 1
    fi
fi

# The setup wizard, from the Emuendo server.
mkdir -p "$APP_DIR"
tmp="$(mktemp -d)"
echo "Downloading the Emuendo setup from $SETUP_URL ..."
if ! curl -fsSL --max-time 60 "$SETUP_URL" -o "$tmp/setup.zip" \
   || ! unzip -q -o "$tmp/setup.zip" Emuendo-Setup.py -d "$tmp" \
   || ! python3 -m py_compile "$tmp/Emuendo-Setup.py" 2>/dev/null; then
    rm -rf "$tmp"
    dialog --title "$APPNAME" --msgbox "Could not download the Emuendo setup. Check the network and try again; if it keeps failing, the Emuendo server may be offline." 9 64
    exit 1
fi
mv -f "$tmp/Emuendo-Setup.py" "$SETUP"
rm -rf "$tmp"
echo "Saved $SETUP"

# Ports launcher: fetch the latest setup, then run the wizard full screen in Chrome.
mkdir -p "$PORTS_DIR/images"
cat > "$PORT_SCRIPT" <<'PORT'
#!/bin/bash
# Emuendo setup wizard (BUA add-on). Close it with the wizard's Close button, or Hotkey + Start.
export $(cat /proc/1/environ | tr '\0' '\n')
export DISPLAY=:0.0
APP_DIR="/userdata/system/add-ons/emuendo"
SETUP="$APP_DIR/Emuendo-Setup.py"
CHROME="/userdata/system/add-ons/google-chrome/GoogleChrome.AppImage"
LOG="/userdata/system/logs/emuendo.log"
mkdir -p /userdata/system/logs
exec >>"$LOG" 2>&1
echo "$(date): starting the Emuendo setup"
# The latest setup from the Emuendo server; the saved copy if it can't be reached.
tmp="$(mktemp -d)"
if curl -fsSL --max-time 15 "https://emuendo.duckdns.org/setup" -o "$tmp/setup.zip" \
   && unzip -q -o "$tmp/setup.zip" Emuendo-Setup.py -d "$tmp" \
   && python3 -m py_compile "$tmp/Emuendo-Setup.py" 2>/dev/null; then
    mv -f "$tmp/Emuendo-Setup.py" "$SETUP"
else
    echo "Could not fetch the latest setup; using the saved one."
fi
rm -rf "$tmp"
cd "$APP_DIR" && python3 "$SETUP" --kiosk "$CHROME"
echo "$(date): Emuendo setup closed"
PORT
chmod +x "$PORT_SCRIPT"

# Controller: the wizard reads the controller itself; Hotkey + Start closes it.
curl -fsSL "$BUA_RAW/extra/Emuendo.sh.keys" -o "$KEYS_PATH" || echo "Could not download the controller file (Hotkey + Start to close)."
curl -fsSL "$BUA_RAW/extra/emuendo-logo.png" -o "$IMAGE" || echo "Could not download the logo."

# Ports list entry (replaces an older one). The picture is set as image and thumbnail: themes use one or the other.
if [ ! -f "$GAMELIST" ]; then
    echo '<?xml version="1.0" encoding="UTF-8"?><gameList></gameList>' > "$GAMELIST"
fi
xmlstarlet ed -d "/gameList/game[path='./Emuendo.sh']" \
  -s "/gameList" -t elem -n "game" -v "" \
  -s "/gameList/game[last()]" -t elem -n "path" -v "./Emuendo.sh" \
  -s "/gameList/game[last()]" -t elem -n "name" -v "Emuendo" \
  -s "/gameList/game[last()]" -t elem -n "desc" -v "Private online play for the Switch games you own, with friends and family: Mario Kart 8 Deluxe, Super Smash Bros. Ultimate and Splatoon 2 on Ryujinx. Opens the Emuendo setup: request an invite or enter your invite code." \
  -s "/gameList/game[last()]" -t elem -n "image" -v "./images/emuendo-logo.png" \
  -s "/gameList/game[last()]" -t elem -n "thumbnail" -v "./images/emuendo-logo.png" \
  "$GAMELIST" > "$GAMELIST.tmp" && mv "$GAMELIST.tmp" "$GAMELIST"

curl -s http://127.0.0.1:1234/reloadgames >/dev/null
echo "Emuendo is in Ports. Open Ports > Emuendo to request an invite or enter your invite code, then set up online play."
echo "Use the controller; the Exit button or Hotkey + Start closes it."
