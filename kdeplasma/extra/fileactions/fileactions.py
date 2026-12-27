#!/usr/bin/env python3
"""Batocera's own tools in KDE Plasma: the file manager's right-click
actions in Dolphin, the network and Bluetooth in the system tray, and
Batocera's settings (as in EmulationStation) as an app and in System Settings.

Batocera's file manager (PCManFM, F1 without Plasma) reads right-click
actions from /usr/share/file-manager/actions: WINE, DOS and OpenGOAL
toolboxes, PS3/PS4 converters, m3u from a folder, md5 checksums... They run
Batocera's own tools as root, which Plasma's container (Arch Linux, user
plasma) does not have. So, while Plasma runs (kdeplasma-launch.sh starts
"fileactions.py serve" with it, as root, and stops it when Plasma exits):

  - Into Plasma's container (root-owned, rewritten when missing or changed,
    so rebuilding Plasma (running the installer again) gets them back
    within seconds):
      /usr/local/share/kio/servicemenus/batocera-fa-*.desktop
          one Dolphin entry per action, always shown in a "Batocera" submenu
      /usr/local/bin/batocera-file-action
          what the entries run: writes the request into the pipe below
      /usr/local/share/kio/servicemenus/batocera-create-hardlink.desktop
          "Create Hard Link In..." (Plasma's side only, as the plasma user)

  - Here, as root: reads requests from <container>/var/lib/batocera-file-actions/requests
    and runs the action, with its windows (yad) shown inside Plasma. Only
    actions from that folder, only on files under /userdata, and only on the
    items its conditions (folder, file names, file types) match, never an
    arbitrary command. An action made for one item runs once per selected
    item it fits, one after another.

  - The network: Batocera's network in Plasma's system tray instead of
    Plasma's NetworkManager applet (see netbridge.py).

  - Settings: the Batocera Settings app (Network, Bluetooth, Audio, Display,
    Services, System; each page also in System Settings > Batocera) and the
    Batocera Bluetooth tray icon, through Batocera's own tools and
    batocera.conf (see settingsbridge.py). Display also sets Plasma's scale.

  - F1's apps from Plasma's Batocera menu ({"app": "<name>.desktop"}):
    started by start_app() in ../kdeplasma-apps.py, only apps in F1's list.

One pipe takes all of these requests: the request's first key says which.

Actions added for the root user (/userdata/system/.local/share/file-manager/actions)
are included too, unless /userdata/system/configs/kdeplasma/no-root-terminal
exists: Plasma can write there, and those run as root (as with the
KDE Plasma add-on's Batocera Terminal).

  fileactions.py serve      the main loop, while Plasma runs
  fileactions.py install    writes the container's files once and exits
                            (before Plasma starts, so its menus are there)
"""
import configparser
import glob
import importlib.util
import json
import mimetypes
import os
import re
import select
import shlex
import stat
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fa_match  # noqa: E402
import netbridge  # noqa: E402
import settingsbridge  # noqa: E402

# The KDE Plasma add-on's own helpers (F1's apps, the display scale)
_spec = importlib.util.spec_from_file_location("kdeplasma_apps", os.path.join(os.path.dirname(HERE), "kdeplasma-apps.py"))
apps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(apps)

ROOT = "/userdata/system/add-ons/kdeplasma/rootfs"
SYSTEM_ACTIONS = "/usr/share/file-manager/actions"
USER_ACTIONS = "/userdata/system/.local/share/file-manager/actions"
NO_ROOT_TERMINAL = "/userdata/system/configs/kdeplasma/no-root-terminal"
LOG = "/userdata/system/logs/kdeplasma-fileactions.log"
HOST_BIN = "/run/kdeplasma-fileactions-bin"
# In the container
LIB = "/usr/local/lib/batocera-file-actions"
CLIENT = "/usr/local/bin/batocera-file-action"
MENUS = "/usr/local/share/kio/servicemenus"
FIFO_DIR = "/var/lib/batocera-file-actions"
FIFO = FIFO_DIR + "/requests"
MENU_PREFIX = "batocera-fa-"
SUBMENU = "Batocera"
CHECK_EVERY = 15  # seconds between checks that the container's files are there
MAX_FILES = 1000

ID_RE = re.compile(r"[A-Za-z0-9._+-]+")


def log(msg):
    with open(LOG, "a") as f:
        f.write(time.strftime("%F %T ") + msg + "\n")


# ---------------------------------------------------------------- actions

def _list(value):
    return [v.strip() for v in (value or "").split(";") if v.strip()]


def read_action(path):
    """The action in a PCManFM action file, or None if it is not one that
    shows in the right-click menu for files."""
    action_id = os.path.basename(path)[:-len(".desktop")]
    if not ID_RE.fullmatch(action_id):
        return None
    parser = configparser.RawConfigParser(strict=False, interpolation=None)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
        entry = dict(parser["Desktop Entry"])
    except (configparser.Error, KeyError, UnicodeDecodeError):
        return None
    if entry.get("Type", "Action") != "Action":
        return None
    if entry.get("Enabled", "true").lower() == "false" or entry.get("Hidden", "").lower() == "true":
        return None
    if entry.get("TargetContext", "true").lower() == "false" or not entry.get("Name"):
        return None
    profiles = _list(entry.get("Profiles"))
    section = f"X-Action-Profile {profiles[0]}" if profiles else None
    if not section or not parser.has_section(section):
        return None
    profile = dict(parser[section])
    keys = dict(entry)
    keys.update(profile)  # a profile's conditions add to the action's
    if not profile.get("Exec"):
        return None
    return {
        "id": action_id,
        "name": entry["Name"],
        "icon": entry.get("Icon") or profile.get("Icon") or "",
        "exec": profile["Exec"],
        "mimetypes": _list(keys.get("MimeTypes")) or ["all/all"],
        "basenames": _list(keys.get("Basenames")),
        "matchcase": keys.get("Matchcase", "true").lower() != "false",
        "folders": _list(keys.get("Folders")),
        "count": keys.get("SelectionCount", "").strip() or None,
    }


def load_actions():
    dirs = [SYSTEM_ACTIONS]
    if not os.path.exists(NO_ROOT_TERMINAL):
        dirs.insert(0, USER_ACTIONS)  # the user's own win, as in PCManFM
    actions = {}
    for d in dirs:
        for path in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            a = read_action(path)
            if a and a["id"] not in actions:
                actions[a["id"]] = a
    return actions


# ------------------------------------------------- the container's files

def icon_for(a):
    if a["icon"]:
        return a["icon"]
    if a["id"].startswith("system.md5"):
        return "document-properties"
    if "symlink" in a["id"]:
        return "emblem-symbolic-link"
    return "applications-games"


def service_menu(a):
    """Always in Dolphin's Batocera submenu, whatever is selected; whether it
    applies is checked when it runs (see run_request)."""
    lines = ["[Desktop Entry]", "Type=Service",
             "# Written by kdeplasma-fileactions from " + a["id"] + ".desktop (Batocera's file manager)",
             "MimeType=all/all;",
             "Actions=run",
             "X-KDE-Submenu=" + SUBMENU]
    name = a["name"].strip().replace("\n", " ")
    lines += ["", "[Desktop Action run]", "Name=" + name, "Icon=" + icon_for(a),
              f"Exec={CLIENT} {a['id']} %F", ""]
    return "\n".join(lines)


HARDLINK_MENU = """[Desktop Entry]
Type=Service
# Written by kdeplasma-fileactions
MimeType=all/all;
Actions=createHardlink
X-KDE-Priority=TopLevel

[Desktop Action createHardlink]
Name=Create Hard Link In…
Icon=edit-link
Exec=%s/create-hardlink %%F
""" % LIB

def put(path, data, mode=0o644):
    """Writes a root-owned file into the container if it differs. Refuses to
    write through a link (the container's /usr/local belongs to root, but be
    sure)."""
    full = ROOT + path
    d = os.path.dirname(full)
    os.makedirs(d, mode=0o755, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    try:
        st = os.lstat(full)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            os.unlink(full)
        else:
            with open(full, "rb") as f:
                if f.read() == data and stat.S_IMODE(st.st_mode) == mode:
                    return False
    except FileNotFoundError:
        pass
    tmp = full + ".tmp"
    if os.path.lexists(tmp):
        os.unlink(tmp)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, full)
    return True


def install(actions):
    """The container's files; True when something changed."""
    if not os.path.isdir(ROOT + "/usr/bin"):
        return False
    changed = False
    src = os.path.join(HERE, "container")
    for name, mode in (("create-hardlink", 0o755), ("pick-folder.qml", 0o644)):
        with open(os.path.join(src, name), "rb") as f:
            changed |= put(f"{LIB}/{name}", f.read(), mode)
    with open(os.path.join(src, "batocera-file-action"), "rb") as f:
        changed |= put(CLIENT, f.read(), 0o755)
    changed |= netbridge.install(put, src)
    changed |= install_settings(src)
    changed |= put(f"{MENUS}/batocera-create-hardlink.desktop", HARDLINK_MENU)
    # "Create Symlink In...", which this replaces
    for old in (f"{MENUS}/batocera-create-symlink.desktop", f"{LIB}/create-symlink"):
        if os.path.lexists(ROOT + old):
            os.unlink(ROOT + old)
            changed = True
    wanted = set()
    for a in actions.values():
        name = f"{MENU_PREFIX}{a['id']}.desktop"
        wanted.add(name)
        changed |= put(f"{MENUS}/{name}", service_menu(a))
    for old in glob.glob(f"{ROOT}{MENUS}/{MENU_PREFIX}*.desktop"):
        if os.path.basename(old) not in wanted:
            os.unlink(old)
            changed = True
    return changed


SETTINGS_APP = "/usr/local/lib/batocera-file-actions/settings"
SETTINGS_PAGES = [  # page, name, icon, System Settings category, comment
    ("network", "Network", "preferences-system-network", "batocera", "Wired and Wi-Fi"),
    ("bluetooth", "Bluetooth", "preferences-system-bluetooth", "batocera", "Controllers, headsets and other devices"),
    ("audio", "Audio", "audio-card", "batocera", "Output device and volume"),
    ("display", "Display", "video-display", "batocera", "EmulationStation's screen, resolution and rotation"),
    ("services", "Services", "preferences-system-services", "batocera", "Batocera services and add-ons"),
    ("system", "System", "preferences-system", "batocera", "Host name, time zone and keyboard"),
]
SETTINGS_CATEGORY = """[Desktop Entry]
Type=Service
# Written by kdeplasma-fileactions
X-KDE-System-Settings-Category=batocera
X-KDE-System-Settings-Parent-Category=
X-KDE-Weight=5
Icon=applications-games
Name=Batocera
Comment=Batocera's own settings, the same as in EmulationStation
"""


def install_settings(src):
    """The Batocera Settings app (one window, a page each), its entry in the
    app menu, and one entry per page in System Settings' Batocera section."""
    changed = False
    for f in sorted(glob.glob(os.path.join(src, "settings", "*"))):
        with open(f, "rb") as fh:
            changed |= put(f"{SETTINGS_APP}/{os.path.basename(f)}", fh.read())
    # The QML runtime under the app's own name: Qt makes the window's app id
    # from it (org.qt-project.batocera-settings), so the taskbar shows Batocera
    # Settings' name and icon (StartupWMClass below) instead of the runtime's
    try:
        with open(ROOT + "/usr/bin/qml6", "rb") as fh:
            changed |= put(f"{LIB}/batocera-settings", fh.read(), 0o755)
    except OSError:
        pass
    for name in ("batocera-ask", "batocera-settings"):
        with open(os.path.join(src, name), "rb") as fh:
            changed |= put(f"/usr/local/bin/{name}", fh.read(), 0o755)
    with open(os.path.join(src, "btplasmoid", "metadata.json"), "rb") as fh:
        changed |= put("/usr/local/share/plasma/plasmoids/org.batocera.bluetooth/metadata.json", fh.read())
    with open(os.path.join(src, "btplasmoid", "main.qml"), "rb") as fh:
        changed |= put("/usr/local/share/plasma/plasmoids/org.batocera.bluetooth/contents/ui/main.qml", fh.read())
    changed |= put("/usr/local/share/systemsettings/categories/settings-batocera.desktop", SETTINGS_CATEGORY)
    changed |= put("/usr/local/share/applications/batocera-settings.desktop",
                   "[Desktop Entry]\nType=Application\n# Written by kdeplasma-fileactions\n"
                   "Name=Batocera Settings\nComment=Batocera's settings, the same as in EmulationStation\n"
                   "Icon=preferences-system\nExec=/usr/local/bin/batocera-settings\n"
                   "Categories=Settings;System;\nKeywords=batocera;network;wifi;bluetooth;audio;display;services;\n"
                   "StartupWMClass=org.qt-project.batocera-settings\n")
    for page, name, icon, cat, comment in SETTINGS_PAGES:
        changed |= put(f"/usr/local/share/applications/batocera-settings-{page}.desktop",
                       "[Desktop Entry]\nType=Application\n# Written by kdeplasma-fileactions\n"
                       f"Name={name}\nComment={comment}\nIcon={icon}\n"
                       f"Exec=/usr/local/bin/batocera-settings {page}\nNoDisplay=true\n"
                       f"X-KDE-System-Settings-Parent-Category={cat}\n"
                       f"X-KDE-Weight={10 * (SETTINGS_PAGES.index((page, name, icon, cat, comment)) + 1)}\n")
    return changed


def make_fifo():
    """The request pipe: root-owned folder, so Plasma cannot swap the pipe;
    plasma may write requests, not read them. Returns its path or None."""
    if not os.path.isdir(ROOT + "/usr/bin"):
        return None
    d = ROOT + FIFO_DIR
    if os.path.islink(d):
        os.unlink(d)
    os.makedirs(d, mode=0o755, exist_ok=True)
    os.chown(d, 0, 0)
    os.chmod(d, 0o755)
    path = ROOT + FIFO
    try:
        st = os.lstat(path)
        if not stat.S_ISFIFO(st.st_mode):
            os.unlink(path)
            raise FileNotFoundError
    except FileNotFoundError:
        os.mkfifo(path, 0o622)
    os.chown(path, 0, 0)
    os.chmod(path, 0o622)
    return path


def make_host_bin():
    """The toolboxes check that PCManFM is running (pgrep -x pcmanfm): here
    Dolphin is the file manager asking."""
    os.makedirs(HOST_BIN, exist_ok=True)
    w = os.path.join(HOST_BIN, "pgrep")
    with open(w, "w") as f:
        f.write("#!/bin/sh\n# Dolphin stands in for PCManFM (kdeplasma-fileactions)\n"
                '[ $# -eq 2 ] && [ "$1" = "-x" ] && [ "$2" = "pcmanfm" ] && exit 0\n'
                'exec /bin/pgrep "$@"\n')
    os.chmod(w, 0o755)


# ------------------------------------------------------------ running

def newest(pattern):
    found = sorted(glob.glob(pattern), key=os.path.getmtime)
    return found[-1] if found else None


def plasma_env():
    """Batocera's environment with Plasma's screen (KWin's Wayland and
    Xwayland), as the KDE Plasma add-on starts F1's apps."""
    env = {k: v for k, v in os.environ.items() if k in ("LANG", "LC_ALL", "TZ")}
    env.update(HOME="/userdata/system", USER="root", LOGNAME="root", SHELL="/bin/bash",
               XDG_RUNTIME_DIR="/var/run", LANG=env.get("LANG", "en_US.UTF-8"),
               PATH=HOST_BIN + ":/usr/bin:/bin:/usr/sbin:/sbin")
    runtime = os.path.join(ROOT, "run/user/1000")
    wayland = newest(os.path.join(runtime, "wayland-[0-9]"))
    xsock = newest(os.path.join(ROOT, "tmp/.X11-unix/X[0-9]*"))
    xauth = newest(os.path.join(runtime, "xauth_*"))
    if wayland:
        env["WAYLAND_DISPLAY"] = wayland
    if xsock:
        env["DISPLAY"] = ":" + os.path.basename(xsock)[1:]
    if xauth:
        env["XAUTHORITY"] = xauth
    return env


def complain(text):
    log("refused: " + text)
    try:
        subprocess.Popen(["yad", "--title=Batocera file action", "--image=dialog-information",
                          "--text=" + text.replace("&", "&amp;").replace("<", "&lt;"),
                          "--button=OK:0", "--center"], env=plasma_env(),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def host_mime_is_a(path, mime):
    """Batocera has no MIME database tool: the name decides. Dolphin already
    showed the entry only for matching types."""
    extra = {".exe": "application/x-ms-dos-executable", ".com": "application/x-ms-dos-executable",
             ".bat": "application/x-ms-dos-executable", ".msi": "application/x-msi"}
    ext = os.path.splitext(path)[1].lower()
    guessed = extra.get(ext) or mimetypes.guess_type(path)[0]
    if not guessed:
        return True
    if mime.endswith("/*"):
        return guessed.split("/")[0] == mime[:-2]
    return guessed == mime or (mime == "application/x-ms-dos-executable"
                               and guessed in ("application/x-msdownload", "application/x-dosexec"))


FIELD = re.compile(r'"%([a-zA-Z])"|%([a-zA-Z%])')


def field_values(code, files):
    first = files[0]
    if code in "fF":
        return [first] if code == "f" else files
    if code in "uU":
        return ["file://" + first] if code == "u" else ["file://" + p for p in files]
    if code in "dD":
        dirs = [os.path.dirname(p) or "/" for p in files]
        return dirs[:1] if code == "d" else dirs
    if code in "bB":
        names = [os.path.basename(p) for p in files]
        return names[:1] if code == "b" else names
    if code in "wW":
        names = [os.path.splitext(os.path.basename(p))[0] for p in files]
        return names[:1] if code == "w" else names
    if code in "xX":
        exts = [os.path.splitext(p)[1].lstrip(".") for p in files]
        return exts[:1] if code == "x" else exts
    if code == "c":
        return [str(len(files))]
    return []


def dq(s):
    return '"' + re.sub(r'([\\"$`])', r"\\\1", s) + '"'


def in_script(script, files):
    """Field codes inside a shell script (bash -c '...'): quoted for the shell;
    "%f" (already in double quotes) is escaped for double quotes."""
    def sub(m):
        if m.group(1):
            return " ".join(dq(v) for v in field_values(m.group(1), files))
        code = m.group(2)
        if code == "%":
            return "%"
        return " ".join(shlex.quote(v) for v in field_values(code, files))
    return FIELD.sub(sub, script)


def command(exec_line, files):
    args = []
    words = shlex.split(exec_line)
    for i, w in enumerate(words):
        if i > 0 and words[i - 1] == "-c":
            args.append(in_script(w, files))
        elif re.fullmatch(r"%[a-zA-Z]", w):
            args.extend(field_values(w[1], files))
        else:
            args.append(re.sub(r"%([a-zA-Z%])",
                               lambda m: "%" if m.group(1) == "%" else " ".join(field_values(m.group(1), files)), w))
    return args


def run_request(line, actions):
    try:
        req = json.loads(line)
        action_id, files = req["id"], req["files"]
        if not (isinstance(action_id, str) and isinstance(files, list)
                and all(isinstance(p, str) for p in files) and 0 < len(files) <= MAX_FILES):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        log(f"refused: bad request {line[:200]!r}")
        return
    action = actions.get(action_id)
    if action is None:
        complain(f"“{action_id}” is not one of Batocera's file actions.")
        return
    # Plasma's /userdata is Batocera's /userdata; nothing else is shared
    host_files = []
    for p in files:
        p = os.path.normpath(p)
        real = os.path.realpath(p)
        if not (p.startswith("/userdata/") and (real == "/userdata" or real.startswith("/userdata/") or real.startswith("/media/"))) \
                or not os.path.lexists(p) or "\n" in p:
            complain(f"{action['name']}: only works on files in /userdata (not {p}).")
            return
        # The path as checked, links resolved: the action gets that one,
        # so a link changed in the meantime cannot point it elsewhere
        host_files.append(real)
    if fa_match.applies(action, host_files, host_mime_is_a):
        runs = [host_files]
    else:
        # Several items, action made for one (or only some fit): each that fits
        runs = [[p] for p in host_files if fa_match.applies(action, [p], host_mime_is_a)]
    if not runs:
        names = ", ".join(os.path.basename(p) for p in host_files[:5])
        more = f" and {len(host_files) - 5} more" if len(host_files) > 5 else ""
        complain(f"{action['name']} does not apply to {names}{more}.\n\n"
                 f"{explain(action)}")
        return
    threading.Thread(target=run_all, args=(action, runs), daemon=True).start()


def explain(action):
    """What the action needs, in words, from its conditions."""
    parts = []
    mimes = [m for m in action["mimetypes"] if not m.startswith("!")]
    if mimes == ["inode/directory"]:
        parts.append("a folder")
    elif mimes == ["all/allfiles"]:
        parts.append("a file")
    elif mimes and mimes != ["all/all"]:
        parts.append("a file of type " + ", ".join(mimes))
    names = [b for b in action["basenames"] if not b.startswith("!")]
    if names:
        parts.append("named " + " or ".join(names))
    folders = [f for f in action["folders"] if not f.startswith("!")]
    if folders:
        parts.append("in a folder like " + " or ".join(folders))
    return "It works on " + " ".join(parts) + "." if parts else ""


def run_all(action, runs):
    """One run per item when the action takes one; one after another, so
    their windows do not pile up."""
    for files in runs:
        args = command(action["exec"], files)
        cwd = os.path.dirname(files[0]) or "/userdata"
        log(f"running {action['id']}: {args}")
        try:
            with open(LOG, "a") as out:
                subprocess.run(args, env=plasma_env(), cwd=cwd, stdin=subprocess.DEVNULL,
                               stdout=out, stderr=out, start_new_session=True, close_fds=True)
        except OSError as e:
            complain(f"{action['name']} could not start: {e}")
            return


def app_request(line):
    """{"app": "<name>.desktop"}: one of F1's apps (kdeplasma-apps.py)."""
    try:
        name = json.loads(line)["app"]
        if not (isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9._+-]+\.desktop", name)):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        log(f"refused: bad request {line[:200]!r}")
        return
    with open(apps.LOG, "a") as out:
        apps.start_app(name, ROOT, out)


def serve():
    make_host_bin()
    apps.make_host_bin()
    settingsbridge.setup(ROOT, put, apps)
    actions, fd, keep, fifo, ino = {}, None, None, None, None
    buf = b""
    last_check = 0
    while True:
        now = time.monotonic()
        if now - last_check >= CHECK_EVERY or fd is None:
            last_check = now
            try:
                actions = load_actions()
                if install(actions):
                    log(f"container files written ({len(actions)} actions)")
                path = make_fifo()
                st = os.stat(path) if path else None
                if path is None or (st and st.st_ino != ino):
                    for x in (fd, keep):
                        if x is not None:
                            os.close(x)
                    fd = keep = None
                    buf = b""
                    if path:
                        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                        keep = os.open(path, os.O_WRONLY | os.O_NONBLOCK)  # no EOF between writers
                        ino = st.st_ino
            except OSError as e:
                log(f"setup: {e}")
        if fd is None:
            time.sleep(CHECK_EVERY)
            continue
        try:
            netbridge.tick(ROOT, FIFO_DIR, put)
            settingsbridge.tick()
        except Exception as e:
            log(f"network/settings: {e!r}")
        ready, _, _ = select.select([fd], [], [], netbridge.TICK)
        if not ready:
            continue
        try:
            data = os.read(fd, 65536)
        except BlockingIOError:
            continue
        buf += data
        if len(buf) > 4 << 20:
            log("refused: request too long")
            buf = b""
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if line.strip():
                try:
                    text = line.decode("utf-8", "replace")
                    if text.lstrip().startswith('{"net"'):
                        netbridge.request(text)
                    elif text.lstrip().startswith('{"ask"'):
                        settingsbridge.request(text)
                    elif text.lstrip().startswith('{"app"'):
                        app_request(text)
                    else:
                        run_request(text, actions)
                except Exception as e:  # one bad request must not stop the service
                    log(f"error: {e!r}")


if __name__ == "__main__":
    os.umask(0o022)  # Plasma (user plasma) has to read what this writes
    if sys.argv[1:] == ["serve"]:
        serve()
    elif sys.argv[1:] == ["install"]:
        print("changed" if install(load_actions()) else "up to date")
    else:
        print(__doc__)
        sys.exit(1)
