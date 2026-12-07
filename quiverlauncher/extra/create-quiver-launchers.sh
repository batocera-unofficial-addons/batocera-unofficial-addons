#!/bin/bash
# Creates an EmulationStation launcher in /userdata/roms/quiver for every app
# installed through Quiver Launcher, and removes launchers for apps that are gone.
#
# Quiver Launcher 4 (x86_64): reads its library in data/ (QUIVER_DATA) and
# starts each app with run-app.sh, which asks Quiver to start it.
# Quiver Launcher 3 (arm64 has no 4.x yet): reads apps.json beside the AppImage
# and starts each app's program directly.
#
# Usage:
#   create-quiver-launchers.sh          scan every LOOP_DELAY seconds (while Quiver runs)
#   create-quiver-launchers.sh --once   scan once and exit

########################
# CONFIG
########################

QUIVER_DIR="/userdata/system/add-ons/quiverlauncher"
ROMS="/userdata/roms/quiver"
LOOP_DELAY=10

mkdir -p "$ROMS/images"

########################
# Scan
########################

scan() {
    python3 - "$QUIVER_DIR" "$ROMS" <<'PYEOF'
import glob, json, os, re, shutil, sys, urllib.request
import xml.etree.ElementTree as ET

quiver_dir, roms = sys.argv[1], sys.argv[2]
data_dir = os.environ.get("QUIVER_DATA") or os.path.join(quiver_dir, "data")
images = os.path.join(roms, "images")
gamelist_path = os.path.join(roms, "gamelist.xml")
MARKER = "# quiver-app: "
RUN_APP = os.path.join(quiver_dir, "run-app.sh")
STOP_APP = os.path.join(quiver_dir, "stop-app.sh")

def load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

def sh_quote(s):
    return "'" + s.replace("'", "'\\''") + "'"

def keys_json(target):
    return json.dumps({"actions_player1": [{
        "trigger": ["hotkey", "start"], "type": "exec",
        "target": target, "description": "Close app"}]}, indent=4) + "\n"

# ---------------------------------------------------------------------------
# Quiver Launcher 4
# ---------------------------------------------------------------------------

def wine_available():
    """What bin/wine (and Quiver) can run Windows apps with."""
    found = [os.environ.get("QUIVER_WINE", ""), "/usr/bin/wine"]
    found += glob.glob("/usr/wine/*/bin/wine") + glob.glob("/userdata/system/wine/custom/*/bin/wine")
    return any(w and os.access(w, os.X_OK) for w in found)

def apps_v4():
    installs = load_json(os.path.join(data_dir, "installs.json"))
    if not isinstance(installs, dict):
        return None
    library = load_json(os.path.join(data_dir, "library.json")) or []
    catalog = load_json(os.path.join(data_dir, "catalog.json")) or {}
    saved = load_json(os.path.join(data_dir, "apps-folder.json")) or {}
    apps_folder = saved.get("path") if os.path.isabs(str(saved.get("path", ""))) else os.path.join(data_dir, "apps")
    items = {i.get("id"): i for i in library if isinstance(i, dict) and i.get("id")}
    if isinstance(catalog, list):
        catalog = {c.get("id"): c for c in catalog if isinstance(c, dict)}
    has_wine = wine_available()

    apps = []
    for app_id, install in installs.items():
        if not isinstance(install, dict):
            continue
        item = items.get(app_id, {})
        if item.get("removed"):
            continue
        entry = catalog.get(app_id) or {}
        overrides = item.get("overrides") or {}
        # The name Quiver's library shows: its games' titles, else the
        # project's name (library-tile.tsx, namesOf)
        games = ", ".join(g["title"] for g in entry.get("games") or []
                          if isinstance(g, dict) and isinstance(g.get("title"), str))
        name = (overrides.get("name") or (item.get("custom") or {}).get("name")
                or (item.get("local") or {}).get("name") or games
                or entry.get("projectName") or entry.get("name") or app_id)

        # Installed: a program it names (a Windows installer's, or one the
        # player picked) is there, or its folder is
        program = install.get("program")
        folder = install.get("dir") or (os.path.join(apps_folder, install["folder"]) if install.get("folder") else None)
        if not ((program and os.path.exists(program)) or (folder and os.path.isdir(folder))):
            continue
        if install.get("wine") and not has_wine:
            print(f"Skipping {name}: Windows app, and this Batocera has no Wine (x86_64 only)")
            continue

        art = entry.get("libraryArt") or {}
        icons = [overrides.get("cover"), entry.get("artwork"), art.get("logo"), art.get("capsule")]
        apps.append({
            "key": app_id,
            "name": name,
            "launcher": f"exec {sh_quote(RUN_APP)} {sh_quote(app_id)}",
            "keys": keys_json(STOP_APP),
            "icon": next((u for u in icons if isinstance(u, str) and u.startswith(("http://", "https://"))), None),
        })
    return apps

# ---------------------------------------------------------------------------
# Quiver Launcher 3
# ---------------------------------------------------------------------------

# Windows apps run through Batocera's Wine, which only x86_64 Batocera has
HAS_BATOCERA_WINE = shutil.which("batocera-wine") is not None

# Candidate rules follow Quiver 3's own (GameInstallationService.FindExecutableCandidates on Linux)
NATIVE_EXT = (".appimage", ".x86_64", ".arm64", ".aarch64")
NOT_NATIVE = NATIVE_EXT + (".txt", ".dll", ".so", ".json", ".sh", ".exe")
METADATA = {"version.txt", "installed-build.txt", "lastplayed.txt", "selected_executable.txt",
            "flatpak-install.json", "flatpak-install.pending.json"}
SKIP = re.compile(r"(unins|setup|install|crash|redist|dxsetup|launcherhelper)", re.I)
WRAPPERS = ("launch.sh", "start.sh", "run.sh")

def is_compat_dir(path):
    return os.path.basename(path) in (".steam-compat-data", ".wine-prefix") or (
        os.path.isdir(os.path.join(path, "dosdevices")) and os.path.isdir(os.path.join(path, "drive_c")))

def is_elf(path):
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"\x7fELF"
    except OSError:
        return False

def candidates(game_path, recurse):
    files = []
    for root, dirs, names in os.walk(game_path):
        dirs[:] = [d for d in dirs if not is_compat_dir(os.path.join(root, d))]
        files += [os.path.join(root, n) for n in names
                  if n.lower() not in METADATA and not SKIP.search(n)]
        if not recurse:
            break
    low = lambda f: os.path.basename(f).lower()
    native = [f for f in files if low(f).endswith(NATIVE_EXT)]
    native += [f for f in files if not low(f).endswith(NOT_NATIVE) and ".so." not in low(f) and is_elf(f)]
    exes = [] if native else [f for f in files if low(f).endswith(".exe")]
    scripts = [f for f in files if low(f).endswith(".sh")]
    return native + exes + scripts

def find_executable(game_path):
    """Quiver's saved choice, else the only candidate (top level first), else a
    launch/start/run.sh wrapper script."""
    selected = os.path.join(game_path, "selected_executable.txt")
    if os.path.isfile(selected):
        with open(selected, encoding="utf-8-sig") as f:
            exe = f.read().strip()
        if exe and os.path.exists(exe):
            return exe, None
    for recurse in (False, True):
        found = candidates(game_path, recurse)
        if len(found) == 1:
            return found[0], None
        if len(found) > 1:
            wrappers = [f for f in found if os.path.basename(f).lower() in WRAPPERS]
            if len(wrappers) == 1:
                return wrappers[0], None
            return None, f"{len(found)} executables found; choose one in Quiver"
    return None, "no executable found"

def folder_pattern(folder):
    """pkill -f pattern for any process started from the folder. An AppImage
    runs its program as a separate process, so killing the AppImage alone
    leaves the app open. The [/] keeps the pattern from matching the shell
    that runs pkill."""
    escaped = re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\1", folder.rstrip("/") + "/")
    return "[/]" + escaped[1:] if escaped.startswith("/") else escaped

def apps_v3():
    library = load_json(os.path.join(quiver_dir, "apps.json"))
    if library is None:
        return None
    settings = load_json(os.path.join(quiver_dir, "settings.json")) or {}
    apps_path = settings.get("AppsPath") or os.path.join(quiver_dir, "Apps")

    apps = []
    for app in library.get("apps", []):
        name, folder = app.get("name"), app.get("folderName")
        if not name or not folder:
            continue
        game_path = app.get("installPath") or os.path.join(apps_path, folder)
        if not os.path.isdir(game_path):
            continue  # not installed
        exe, why = find_executable(game_path)
        if exe and exe.lower().endswith(".exe") and not HAS_BATOCERA_WINE:
            exe, why = None, "Windows app, and this Batocera has no Wine (x86_64 only)"
        if not exe:
            print(f"Skipping {name}: {why}")
            continue
        q = sh_quote(exe)
        if exe.lower().endswith(".exe"):
            run, stop = f"batocera-wine windows play {q}", "batocera-wine windows stop"
        else:
            run = f"cd {sh_quote(os.path.dirname(exe))} && exec {q}"
            stop = "pkill -f " + sh_quote(folder_pattern(game_path))
        apps.append({"key": folder, "name": name, "launcher": run,
                     "keys": keys_json(stop), "icon": app.get("appIconUrl")})
    return apps

# ---------------------------------------------------------------------------
# Launchers, images and gamelist
# ---------------------------------------------------------------------------

def to_png(data):
    """PNG bytes for a PNG, or the largest PNG frame of an ICO; None otherwise."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return data
    if data[:4] != b"\x00\x00\x01\x00":
        return None
    best, best_size = None, -1
    for i in range(int.from_bytes(data[4:6], "little")):
        entry = data[6 + 16 * i: 22 + 16 * i]
        if len(entry) < 16:
            break
        size = (entry[0] or 256) * (entry[1] or 256)
        length = int.from_bytes(entry[8:12], "little")
        offset = int.from_bytes(entry[12:16], "little")
        frame = data[offset:offset + length]
        if frame[:8] == b"\x89PNG\r\n\x1a\n" and size > best_size:
            best, best_size = frame, size
    return best

def slug(name):
    s = re.sub(r"[^A-Za-z0-9._ -]+", "", name).strip().replace(" ", "_")
    return s or "app"

def write_if_changed(path, text, mode=None):
    try:
        with open(path) as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    with open(path, "w") as f:
        f.write(text)
    if mode:
        os.chmod(path, mode)
    return True

def fetch_image(url, base, name):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BUA"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = r.read()
        if data[:3] == b"\xff\xd8\xff":
            ext = ".jpg"
        else:
            ext, data = ".png", to_png(data)
        if not data:
            print(f"No image for {name}: icon is not PNG/JPEG")
            return None
        with open(os.path.join(images, base + ext), "wb") as f:
            f.write(data)
        return base + ext
    except Exception as e:
        print(f"No image for {name}: {e}")
        return None

# Quiver 4's library once it has apps. Until then a Quiver 3 library beside it
# (not imported into 4 yet) keeps its launchers.
apps = apps_v4()
if not apps:
    apps = apps_v3() or apps
if apps is None:
    print("No Quiver library yet")
    sys.exit(0)

# Load or create the gamelist
try:
    tree = ET.parse(gamelist_path)
    gamelist = tree.getroot()
except (OSError, ET.ParseError):
    gamelist = ET.Element("gameList")
    tree = ET.ElementTree(gamelist)
entries = {g.findtext("path"): g for g in gamelist.findall("game")}
changed = False

wanted = {}  # launcher file name -> app key
for app in sorted(apps, key=lambda a: a["name"].lower()):
    name = app["name"]
    base = slug(name)
    # Two apps with the same name get their own launchers
    n = 2
    while base + ".sh" in wanted:
        base = f"{slug(name)}_{n}"
        n += 1
    sh_name = base + ".sh"
    wanted[sh_name] = app["key"]
    sh_path = os.path.join(roms, sh_name)
    text = f"#!/bin/bash\n{MARKER}{app['key']}\nexport DISPLAY=:0.0\n{app['launcher']}\n"
    if write_if_changed(sh_path, text, 0o755):
        print(f"Launcher for {name}")
    write_if_changed(sh_path + ".keys", app["keys"])

    # Image from the app's icon, downloaded once
    image = next((base + ext for ext in (".png", ".jpg")
                  if os.path.isfile(os.path.join(images, base + ext))), None)
    if not image and app.get("icon"):
        image = fetch_image(app["icon"], base, name)

    # Gamelist entry
    path = "./" + sh_name
    game = entries.get(path)
    if game is None:
        game = ET.SubElement(gamelist, "game")
        ET.SubElement(game, "path").text = path
        ET.SubElement(game, "name").text = name
        entries[path] = game
        changed = True
    if image and game.find("image") is None:
        ET.SubElement(game, "image").text = "./images/" + image
        changed = True

# Remove launchers this script made for apps that are no longer installed
for file in os.listdir(roms):
    if not file.endswith(".sh") or file in wanted:
        continue
    path = os.path.join(roms, file)
    try:
        with open(path) as f:
            ours = any(line.startswith(MARKER) for line in f)
    except OSError:
        continue
    if not ours:
        continue
    print(f"Removing launcher for uninstalled app: {file}")
    os.remove(path)
    for extra in (path + ".keys", os.path.join(images, file[:-3] + ".png"),
                  os.path.join(images, file[:-3] + ".jpg")):
        if os.path.exists(extra):
            os.remove(extra)
    game = entries.pop("./" + file, None)
    if game is not None:
        gamelist.remove(game)
        changed = True

if changed:
    ET.indent(tree)
    tree.write(gamelist_path, encoding="utf-8", xml_declaration=True)
    print("CHANGED")
PYEOF
}

reload_if_changed() {
    if echo "$1" | grep -q '^CHANGED$'; then
        curl -s http://127.0.0.1:1234/reloadgames >/dev/null 2>&1
    fi
    echo "$1" | grep -v '^CHANGED$'
}

if [[ "$1" == "--once" ]]; then
    reload_if_changed "$(scan)"
    exit 0
fi

echo "Quiver launcher generator - checking every ${LOOP_DELAY}s"
while true; do
    reload_if_changed "$(scan)"
    sleep "$LOOP_DELAY"
done
