#!/bin/bash
# Installer for F1: a Ports entry that opens the file manager (PCManFM, part of
# Batocera) on /userdata, so it can be used without a keyboard. Batocera loads
# the controller mapping next to the launcher (F1.sh.keys) when it starts:
#   left stick: mouse    A: left click    B: right click    Y: Enter
#   X: parent folder     Select: Esc      D-pad: arrows     L1/R1: page up/down
#   Hotkey+Start: close
# Same layout as BUA's desktops (Native Desktop, KDE Plasma).
# Nothing is downloaded but the mapping and the logo.
#
# Older versions downloaded AntiMicroX from DRL Edition for the controller.
# That is removed here (by f1_uninstall.sh --old-files-only), unless another
# add-on still uses it.

APP_NAME="F1"
PORTS_DIR="/userdata/roms/ports"
PORT_SCRIPT="${PORTS_DIR}/${APP_NAME}.sh"
LOGO_PATH="${PORTS_DIR}/images/${APP_NAME}-logo.jpg"
GAME_LIST="${PORTS_DIR}/gamelist.xml"
# F1_SRC: another folder (file:// works) to install from, for testing
SRC="${F1_SRC:-https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/f1}"

fail() {
    dialog --title "${APP_NAME}" --msgbox "$1" 8 60
    exit 1
}

command -v pcmanfm >/dev/null || fail "PCManFM, Batocera's file manager, isn't on this system."

echo "Installing ${APP_NAME}..."
mkdir -p "${PORTS_DIR}/images"

# An install of an older version: remove the AntiMicroX it set up
if [ -d /userdata/system/add-ons/f1 ]; then
    echo "Removing the AntiMicroX the old version installed..."
    curl -fsSL "${SRC}/f1_uninstall.sh" | bash -s -- --old-files-only
fi

cat > "${PORT_SCRIPT}" <<'PORT'
#!/bin/bash
# F1 (BUA): the file manager on /userdata. Hotkey+Start closes it.
# The controller mapping is F1.sh.keys, next to this file.
export HOME=/userdata/system
export DISPLAY="${DISPLAY:-:0.0}"
export XDG_MENU_PREFIX=batocera-
export XDG_CONFIG_DIRS=/etc/xdg
# PCManFM's thumbnails; HOME can be on exFAT, which it can't use
export XDG_CACHE_HOME=/tmp/xdg_cache

batocera-mouse show
pcmanfm /userdata &
echo $! > /run/bua-f1.pid
wait $!
rm -f /run/bua-f1.pid
batocera-mouse hide
PORT
chmod +x "${PORT_SCRIPT}"

curl -fsSL -o "${PORT_SCRIPT}.keys" "${SRC}/extra/F1.sh.keys" \
    || fail "Failed to download the controller mapping."
curl -fsSL -o "${LOGO_PATH}" "${SRC}/extra/f1key.jpg"

# Replace an entry left by an earlier install
[ -s "${GAME_LIST}" ] || printf '<?xml version="1.0"?>\n<gameList>\n</gameList>\n' > "${GAME_LIST}"
xmlstarlet ed -L -d "/gameList/game[path='./${APP_NAME}.sh']" "${GAME_LIST}"
xmlstarlet ed -L \
    -s /gameList -t elem -n gameTMP \
    -s //gameTMP -t elem -n path -v "./${APP_NAME}.sh" \
    -s //gameTMP -t elem -n name -v "${APP_NAME}" \
    -s //gameTMP -t elem -n desc -v "The file manager, usable with a controller: left stick moves the mouse, A and B click, Y is Enter, X goes to the parent folder. Hotkey+Start closes it." \
    -s //gameTMP -t elem -n image -v "./images/${APP_NAME}-logo.jpg" \
    -r //gameTMP -v game \
    "${GAME_LIST}"

curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1

echo "${APP_NAME} is installed. Open it from Ports > ${APP_NAME}."
