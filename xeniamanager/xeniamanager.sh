#!/bin/bash
# Xenia Manager for Batocera (x86_64): Xbox 360 DLC, title updates, patches,
# per-game settings (shared with EmulationStation's own options), saves,
# gamer profiles and Xenia Netplay, for the Xenia builds Batocera ships.
# Source and license (MIT): https://github.com/rmach89/xenia-manager-es
#
# Installs the latest Xenia Manager release from GitHub. Running it again (as
# BUA's Updater does) replaces only the program files in
# /userdata/system/xenia-manager; profiles and settings in
# /userdata/system/configs/xenia-manager are kept.
#
# Nothing in /usr is changed. The xenia_manager service only runs at boot:
# it links Xenia Manager's files into place on /userdata, puts back Xenia
# settings a game left changed if it didn't close normally (power cut,
# crash), and lists Xenia Netplay in EmulationStation once it is installed.
# Nothing keeps running in the background.

APPNAME="Xenia Manager"
OWNER="rmach89"
REPO="xenia-manager-es"
APP_DIR="/userdata/system/xenia-manager"
DATA_DIR="/userdata/system/configs/xenia-manager"
INBOX_DIR="/userdata/xbox360-content"
VERSION_FILE="${APP_DIR}/bua-version.json"
SERVICE="/userdata/system/services/xenia_manager"
PORTS_DIR="/userdata/roms/ports"
GAME_LIST="${PORTS_DIR}/gamelist.xml"
PORT_SCRIPT="Xenia Manager.sh"

fail() {
    echo "$1" >&2
    dialog --title "$APPNAME" --msgbox "$1" 10 60
    exit 1
}

# The latest release's tag (v1.16.10), or nothing if GitHub can't be asked.
xm_latest_tag() {
    curl -fsSL --max-time 20 "https://api.github.com/repos/${OWNER}/${REPO}/releases/latest" 2>/dev/null \
        | python3 -c '
import json, re, sys
try:
    tag = str(json.load(sys.stdin).get("tag_name") or "")
except ValueError:
    sys.exit(0)
if re.fullmatch(r"v\d+\.\d+\.\d+", tag):
    print(tag)
'
}

# BUA's Updater: the installed release (from bua-version.json) and the latest one.
xm_bua_register() {
    declare -F bua_register >/dev/null 2>&1 || return 0
    bua_register "$1" "github_release" "$OWNER" "$REPO" "reinstall" \
        "json" "$VERSION_FILE" "version" "$1"
}

# The Updater asks for the latest version this way; nothing is installed.
if [ "${BUA_REGISTRATION_ONLY:-0}" = "1" ]; then
    latest="$(xm_latest_tag)"
    [ -n "$latest" ] || fail "Could not look up the latest Xenia Manager release."
    xm_bua_register "$latest"
    exit $?
fi

[ "$(uname -m)" = x86_64 ] || fail "$APPNAME runs on x86_64 PCs only (Xenia does too). This machine is $(uname -m)."
[ -d /usr/share/batocera ] || fail "$APPNAME is for Batocera."
for tool in python3 curl tar xmlstarlet; do
    command -v "$tool" >/dev/null 2>&1 || fail "$APPNAME can't be installed: $tool is missing."
done
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || fail "$APPNAME needs Python 3.11 or newer (Batocera 42 and later). Found: $(python3 -V 2>&1)."

echo "Looking up the latest $APPNAME release..."
release_tag="$(xm_latest_tag)"
[ -n "$release_tag" ] || fail "Could not look up the latest $APPNAME release. Check the internet connection and try again."
version="${release_tag#v}"

# Download and unpack into a temporary folder first: a failed download or a
# damaged archive leaves a working install as it is.
tmp="$(mktemp -d /userdata/system/.xenia-manager-install.XXXXXX)" || fail "Could not create a temporary folder in /userdata/system."
trap 'rm -rf "$tmp"' EXIT

echo "Downloading $APPNAME $release_tag..."
curl -fL --retry 3 --connect-timeout 20 -o "$tmp/release.tar.gz" \
    "https://github.com/rmach89/xenia-manager-es/archive/refs/tags/${release_tag}.tar.gz" \
    || fail "Downloading $APPNAME $release_tag failed."
tar -xzf "$tmp/release.tar.gz" -C "$tmp" || fail "The $APPNAME download is damaged; nothing was changed."
src="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d -name "${REPO}-*" | head -n 1)"
[ -n "$src" ] && [ -f "$src/app/xenia_manager/__init__.py" ] || fail "The $APPNAME download isn't what was expected; nothing was changed."
grep -qxF "__version__ = \"${version}\"" "$src/app/xenia_manager/__init__.py" \
    || fail "The $APPNAME download doesn't match release $release_tag; nothing was changed."

echo "Installing $APPNAME $release_tag..."
# An earlier install: put back Xenia settings a game left changed, then stop
# its service while the files are replaced.
if [ -x "$APP_DIR/bin/xenia-manager" ]; then
    "$APP_DIR/bin/xenia-manager" recover >/dev/null 2>&1
    batocera-services stop xenia_manager >/dev/null 2>&1
fi

new="$tmp/app"
mkdir -p "$new" || fail "Could not write to $tmp."
cp -r "$src/app/xenia_manager" "$src/app/bin" "$src/assets" "$src/integration" "$new/" \
    && cp "$src/LICENSE" "$src/CREDITS.md" "$src/README.md" "$src/CHANGELOG.md" "$new/" \
    || fail "Copying the $APPNAME files failed; nothing was changed."
find "$new" -name '__pycache__' -type d -prune -exec rm -rf {} +
chmod a+x "$new/bin/xenia-manager" "$new/integration/"*.sh
echo "${version} (${release_tag})" > "$new/VERSION"
printf '{"version": "%s"}\n' "$release_tag" > "$new/bua-version.json"

# Swap the program folder in one step; only program files live there.
rm -rf "${APP_DIR}.old"
if [ -d "$APP_DIR" ]; then
    mv "$APP_DIR" "${APP_DIR}.old" || fail "Could not replace $APP_DIR."
fi
if ! mv "$new" "$APP_DIR"; then
    [ -d "${APP_DIR}.old" ] && mv "${APP_DIR}.old" "$APP_DIR"
    fail "Could not install into $APP_DIR; the earlier version was kept."
fi
rm -rf "${APP_DIR}.old"

mkdir -p "$DATA_DIR" "$INBOX_DIR"
if [ ! -f "$INBOX_DIR/README.txt" ]; then
    cat > "$INBOX_DIR/README.txt" <<'EOF'
Xenia Manager drop folder
-------------------------
Copy Xbox 360 DLC and title update packages here (any sub-folder is fine).
Then open Xenia Manager > "Install from drop folder", or a game's
"Title updates" / "DLC" page. Installed files are moved into Xenia.
EOF
fi

# BUA installed it: BUA updates and uninstalls it. Xenia Manager then leaves
# its own uninstaller out of F1 and its menu, and sends updates to BUA's Updater.
echo bua > "$DATA_DIR/installed-by"
rm -f "$DATA_DIR/installed-by-bua"

# The boot-time service (see the top of this file); starting it now links
# everything into place.
mkdir -p "$(dirname "$SERVICE")"
ln -sfn "$APP_DIR/integration/service.sh" "$SERVICE"
batocera-services enable xenia_manager >/dev/null 2>&1
bash "$SERVICE" start || fail "$APPNAME's service didn't start; see /userdata/system/logs/xenia-manager.log."

# Ports entry, added once; the user's favorite, play count and custom name are kept.
[ -f "$GAME_LIST" ] || printf '<?xml version="1.0"?>\n<gameList/>\n' > "$GAME_LIST"
if ! xmlstarlet sel -t -v "/gameList/game[path='./${PORT_SCRIPT}']/path" "$GAME_LIST" 2>/dev/null | grep -q .; then
    xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
        -s "/gameList/game[last()]" -t elem -n "path" -v "./${PORT_SCRIPT}" \
        -s "/gameList/game[last()]" -t elem -n "name" -v "$APPNAME" \
        -s "/gameList/game[last()]" -t elem -n "desc" -v "Manage Xbox 360 DLC, title updates, patches, per-game settings, saves and Xenia Netplay." \
        -s "/gameList/game[last()]" -t elem -n "image" -v "./images/xenia-manager.png" \
        "$GAME_LIST" > "$GAME_LIST.tmp" && mv "$GAME_LIST.tmp" "$GAME_LIST"
fi
curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

xm_bua_register "$release_tag" || true

echo
echo "$APPNAME $release_tag installed."
echo "  Open it: Ports > Xenia Manager, or F1 > Applications > Xenia Manager."
echo "  Drop DLC and title updates in $INBOX_DIR."
echo "  Updates: BUA's Updater. Uninstall: from BUA."
