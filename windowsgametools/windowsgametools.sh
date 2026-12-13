#!/bin/bash
# Installer for Windows Game Tools: sets up, packs and fixes Windows games
# for Batocera (replaces Winconfig and the Wine Dependencies add-ons).
# Installs the app to /userdata/system/add-ons/windowsgametools and adds it
# to Ports. Everything it does stays in /userdata: it never changes system
# files or saves the overlay.

APPNAME="Windows Game Tools"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
SRC="${WGT_SRC:-${BUA_RAW}/windowsgametools/extra}"   # WGT_SRC: another source, for testing
INSTALL_DIR="/userdata/system/add-ons/windowsgametools"
PORTS_DIR="/userdata/roms/ports"
PORT_SCRIPT="${PORTS_DIR}/WindowsGameTools.sh"
GAMELIST="${PORTS_DIR}/gamelist.xml"
LOGO="windowsgametools-logo.png"
MARQUEE="windowsgametools-marquee.png"

fail() {
    echo "ERROR: $1"
    dialog --title "${APPNAME}" --msgbox "$1" 8 60 2>/dev/null
    exit 1
}

[ "$(uname -m)" = "x86_64" ] || fail "${APPNAME} needs an x86_64 Batocera (Windows games run there only)."
command -v python3 >/dev/null || fail "${APPNAME} needs python3, which this Batocera does not have."
python3 -c "import pygame" 2>/dev/null || fail "${APPNAME} needs pygame, which this Batocera does not have."

echo "Installing ${APPNAME}..."
mkdir -p "${INSTALL_DIR}" "${PORTS_DIR}/images"

# Download to a temporary folder first, so a failed download leaves the
# installed copy as it was
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT
for f in wgt_app.py wgt_core.py wgt_wine_shim.sh icon.png marquee.png; do
    curl -fsSL --retry 3 -o "${tmp}/${f}" "${SRC}/${f}" || fail "Could not download ${f}. Check the network and try again."
done
python3 -m py_compile "${tmp}/wgt_app.py" "${tmp}/wgt_core.py" 2>/dev/null \
    || fail "The downloaded app is damaged. Try again."
cp -f "${tmp}/wgt_app.py" "${tmp}/wgt_core.py" "${tmp}/wgt_wine_shim.sh" "${tmp}/icon.png" "${INSTALL_DIR}/"
chmod 755 "${INSTALL_DIR}/wgt_wine_shim.sh"
rm -rf "${INSTALL_DIR}/__pycache__"

cat > "${INSTALL_DIR}/launch.sh" <<'EOF'
#!/bin/bash
# Starts Windows Game Tools on the Batocera screen (X11 or Wayland).
cd /userdata/system/add-ons/windowsgametools || exit 1
if [ -z "${WAYLAND_DISPLAY}" ] && [ -S /var/run/wayland-0 ]; then
    export WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/var/run
fi
export DISPLAY="${DISPLAY:-:0.0}"
mkdir -p /userdata/system/logs
exec python3 wgt_app.py "$@" > /userdata/system/logs/windows-game-tools.out 2>&1
EOF
chmod 755 "${INSTALL_DIR}/launch.sh"

# Ports entry. No .keys file: the app reads the controller itself, and a
# pad-to-keys mapping would send every press twice.
cat > "${PORT_SCRIPT}" <<'EOF'
#!/bin/bash
/userdata/system/add-ons/windowsgametools/launch.sh
EOF
chmod 755 "${PORT_SCRIPT}"
cp -f "${tmp}/icon.png" "${PORTS_DIR}/images/${LOGO}"
cp -f "${tmp}/marquee.png" "${PORTS_DIR}/images/${MARQUEE}"

if [ ! -s "${GAMELIST}" ]; then
    echo '<?xml version="1.0"?><gameList></gameList>' > "${GAMELIST}"
fi
xmlstarlet ed -d "/gameList/game[path='./WindowsGameTools.sh']" "${GAMELIST}" > "${GAMELIST}.tmp" \
    && mv "${GAMELIST}.tmp" "${GAMELIST}"
xmlstarlet ed \
    -s "/gameList" -t elem -n "game" -v "" \
    -s "/gameList/game[last()]" -t elem -n "path" -v "./WindowsGameTools.sh" \
    -s "/gameList/game[last()]" -t elem -n "name" -v "${APPNAME}" \
    -s "/gameList/game[last()]" -t elem -n "desc" -v "Choose the .exe a Windows game starts, compress or extract games, add Visual C++, DirectX and other components to a game, and fix, back up or reset its Wine bottle." \
    -s "/gameList/game[last()]" -t elem -n "image" -v "./images/${LOGO}" \
    -s "/gameList/game[last()]" -t elem -n "marquee" -v "./images/${MARQUEE}" \
    -s "/gameList/game[last()]" -t elem -n "developer" -v "Batocera Unofficial Add-ons" \
    -s "/gameList/game[last()]" -t elem -n "genre" -v "Tools" \
    "${GAMELIST}" > "${GAMELIST}.tmp" && mv "${GAMELIST}.tmp" "${GAMELIST}"
rm -f "${GAMELIST}.tmp"

curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

echo ""
echo "${APPNAME} installed. Start it from Ports > ${APPNAME}."
if [ -e /userdata/system/configs/bat-drl/WinConfig ] || [ -e /userdata/system/configs/bat-drl/redist ]; then
    echo "The old Winconfig is still installed: the app offers to remove it on its home screen."
fi
