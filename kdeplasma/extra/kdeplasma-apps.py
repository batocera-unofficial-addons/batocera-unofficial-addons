#!/usr/bin/env python3
"""Batocera's F1 > Applications inside the KDE Plasma Desktop.

Those apps (emulator settings, xterm, add-ons...) live on Batocera's side,
which the Plasma container cannot see. So:

  kdeplasma-apps.py menu <plasma home>
      Before Plasma starts: makes a "Batocera" folder in Plasma's app menu
      with one entry per F1 app (and its icon). Rebuilt every start, so new
      add-ons appear and removed ones go.

  Starting them: a menu entry runs batocera-app, which asks Batocera's side
  through the request pipe of fileactions/fileactions.py (running as root
  while Plasma runs, like F1). That calls start_app() here, which starts the
  app with its window shown inside Plasma (KWin's Wayland and Xwayland).
  Only apps in F1's list can be started, never an arbitrary command.

  kdeplasma-apps.py scale apply|restore|set <scale>
      Plasma's display scale (see "Display scale" below): before Plasma
      starts, labwc's screen scale is noted and the saved scale applied;
      after it exits, labwc's own scale is put back; "set" changes it now
      and saves it.

Display scale: KWin runs nested in labwc, and a nested KWin ignores the
scale set in System Settings > Display: it only follows the scale labwc
gives its window. So Batocera Settings > Display (also "Display Scale" in
the Batocera menu) asks this side to set labwc's screen scale while Plasma
runs, saved in /userdata/system/configs/kdeplasma/scale for the next
start. EmulationStation gets its own scale back when Plasma exits.

Also adds "EmulationStation" (Return to EmulationStation) to the app menu
and, once, to the start of the taskbar: it ends the Plasma session straight
away, like logging out without the confirmation.

Terminals: Plasma's Konsole is a shell in the container (Arch Linux, as the
plasma user), where Batocera's commands do not exist. So, as on the other
desktops, Batocera's own root terminal is there too:
  - "Batocera Terminal" (F1's xterm) in the Batocera menu and, once, pinned
    next to the EmulationStation button.
  - Konsole's "Batocera (root)" profile: a root shell on Batocera over SSH
    (asks for Batocera's root password).
  - Konsole's own shell says what it is, and points there when a Batocera
    command is typed in it.
A root terminal lets anything running in Plasma ask for one and so get root
on Batocera, as F1's file manager allows. To leave Batocera Terminal (and the
F1 apps that open a terminal) out, create the file
/userdata/system/configs/kdeplasma/no-root-terminal.

Runs with Batocera's python, from kdeplasma-launch.sh.
"""
import configparser
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

APPS_DIR = "/usr/share/applications"
CATEGORY = "batocera.linux"
LOG = "/userdata/system/logs/kdeplasma-apps.log"
# Inside the container
CLIENT = "/usr/local/bin/batocera-app"
# The request pipe of fileactions.py, inside the container
REQUESTS = "/var/lib/batocera-file-actions/requests"
# "EmulationStation" button: commands inside the container, its menu entry,
# Batocera's logo as its icon (Breeze's game controller if it is missing),
# and the files in plasma's home that keep it pinned only once
ES_EXIT = "/usr/local/bin/return-to-emulationstation"
ES_PIN = "/usr/local/bin/kdeplasma-pin-es-button"
ES_DESKTOP = "batocera-emulationstation.desktop"
ES_LOGOS = ["/usr/share/emulationstation/resources/services/logo-tri.png"]
ES_ICON = ".local/share/icons/batocera-emulationstation.png"
ES_PINNED = ".config/kdeplasma-es-button-pinned"
ES_AUTOSTART = ".config/autostart/kdeplasma-pin-es-button.desktop"
# "Batocera Terminal": F1's xterm, its own entry (not in the Batocera folder)
# so it can be pinned next to the EmulationStation button, once
TERM_APP = "xterm.desktop"
TERM_DESKTOP = "batocera-terminal.desktop"
TERM_PINNED = ".config/kdeplasma-terminal-button-pinned"
# Konsole: the "Batocera (root)" profile and its command (in the container),
# and the note in Konsole's own shell
ROOT_SHELL = "/usr/local/bin/batocera-shell"
KONSOLE_PROFILE = ".local/share/konsole/Batocera.profile"
KONSOLE_DESKTOP = "batocera-konsole.desktop"
BASHRC = ".bashrc"
BASHRC_START = "# BUA kdeplasma: start"
BASHRC_END = "# BUA kdeplasma: end"
# Batocera side: tool wrappers for the apps started here
HOST_BIN = "/run/kdeplasma-hostbin"
NO_ROOT_TERMINAL = "/userdata/system/configs/kdeplasma/no-root-terminal"
# Display scale: the saved choice, labwc's own scales while Plasma runs,
# the choices offered (Batocera Settings > Display), and its menu entry
SCALE_FILE = "/userdata/system/configs/kdeplasma/scale"
SCALE_ORIG = "/run/kdeplasma-scale.orig"
SCALES = ("1", "1.25", "1.5", "1.75", "2", "2.25", "2.5")
SCALE_DESKTOP = "batocera-display-scale.desktop"
TERMINALS = {"xterm", "uxterm", "urxvt", "rxvt", "lxterminal", "xfce4-terminal",
             "konsole", "gnome-terminal", "alacritty", "kitty", "foot", "st"}

# KDE finds a window's icon through a .desktop file named after the window's
# ID (Wayland app_id), directly in an applications folder. F1's shortcuts are
# named differently (cemu-config.desktop, window ID "cemu"), so those windows
# showed the Wayland "W". {window ID: F1 desktop file}, for hidden entries.
WINDOW_IDS = {
    "cemu": "cemu-config", "info.cemu.Cemu": "cemu-config",
    "org.azahar_emu.Azahar": "azahar-config", "dolphin-emu": "dolphin-config",
    "duckstation-qt": "duckstation-config", "batocera-config-flycast": "flycast-config",
    "net.kuribo64.melonDS": "melonds-config", "pcsx2-qt": "pcsx2-config",
    "pcsx2x6-qt": "pcsx2x6-config", "PPSSPP": "ppsspp-config",
    "com.libretro.RetroArch": "retroarch-config", "rpcs3": "rpcs3-config",
    "scummvm": "scummvm-config", "net.shadps4.qtlauncher": "shadps4-config",
    "sm2-emu": "sm2-emu-config", "batocera-config-sm2-emu": "sm2-emu-config",
    "Vita3K": "vita3k-config", "xenia_edge": "xenia-edge-config",
    "yad": "view-eslog", "logi-wheel": "logi-wheel-config",
    "geforce-now": "gfn-geforce-now", "amazon-luna": "luna-amazon-luna",
    "xbox-cloud-gaming": "xcloud-xbox-cloud-gaming", "org.xodusgaming.nexus": "xboxpc",
    "org.localsend.localsend_app": "LocalSend", "quiver-launcher": "QuiverLauncher",
    "net.lutris.Lutris": "Lutris", "io.github.thenotoriousfox.Riverhorse": "Riverhorse",
    "xenia-manager": "xenia-manager", "BUA": "BUA", "SBUA": "SBUA",
}
WINDOW_MARK = "X-Batocera-Window=true"
# Logi Wheel gives its window no ID at all: a KWin rule supplies one
KWIN_RULES = ".config/kwinrulesrc"
KWIN_RULE = """[General]
count=1
rules=logi-wheel-icon

[logi-wheel-icon]
Description=Logi Wheel: use its shortcut's icon
desktopfile=logi-wheel
desktopfilerule=2
title=Logi Wheel
titlematch=1
"""


def opens_root_terminal(desktop, entry):
    """True for a terminal (a root shell, as these apps run as root)."""
    if desktop == "xterm.desktop" or "TerminalEmulator" in entry.get("Categories", "").split(";"):
        return True
    if entry.get("Terminal", "").lower() == "true":
        return True
    try:
        args = shlex.split(entry["Exec"])
    except ValueError:
        return True
    return any(os.path.basename(a) in TERMINALS for a in args)


def read_entry(path):
    """The [Desktop Entry] of a .desktop file, or None if it is not an F1 app
    that Plasma may start."""
    parser = configparser.RawConfigParser(strict=False, interpolation=None)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
        entry = dict(parser["Desktop Entry"])
    except (configparser.Error, KeyError, UnicodeDecodeError):
        return None
    categories = entry.get("Categories", "").split(";")
    if CATEGORY not in categories or entry.get("NoDisplay", "").lower() == "true":
        return None
    if entry.get("Type", "Application") != "Application" or not entry.get("Exec"):
        return None
    if opens_root_terminal(os.path.basename(path), entry) and not root_terminal_allowed():
        return None
    return entry


def root_terminal_allowed():
    return not os.path.exists(NO_ROOT_TERMINAL)


def f1_apps():
    """{desktop file name: entry} for every app in F1 > Applications."""
    apps = {}
    for path in sorted(glob.glob(os.path.join(APPS_DIR, "*.desktop"))):
        entry = read_entry(path)
        if entry:
            apps[os.path.basename(path)] = entry
    return apps


def nice_name(name):
    """F1 shows tool names like "pcsx2-config"; make them read as titles."""
    m = re.fullmatch(r"(.+?)(-emu)?-config", name)
    if m:
        return m.group(1).replace("-", " ").title() + " Settings"
    return name[:1].upper() + name[1:]


def find_icon(icon):
    """A file for the entry's icon: its path, or a lookup by name."""
    if not icon:
        return None
    if icon.startswith("/"):
        return icon if os.path.isfile(icon) else None
    for pattern in (f"/usr/share/pixmaps/{icon}.*", f"/usr/share/icons/batocera/{icon}.*",
                    f"/usr/share/icons/*/*/apps/{icon}.*", f"/usr/share/icons/*/*/*/{icon}.*"):
        found = sorted(glob.glob(pattern))
        if found:
            return found[0]
    return None


def make_window_entries(home, icons):
    """Hidden entries named after window IDs, so windows get their app's icon.
    icons: {F1 desktop file name without .desktop: (name, icon)}"""
    apps_dir = os.path.join(home, ".local/share/applications")
    for path in glob.glob(os.path.join(apps_dir, "*.desktop")):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                ours = WINDOW_MARK in f.read()
        except OSError:  # a broken link, a folder...: not ours
            continue
        if ours:
            os.unlink(path)
    for window_id, app_id in WINDOW_IDS.items():
        path = os.path.join(apps_dir, window_id + ".desktop")
        if app_id not in icons or os.path.lexists(path):
            continue
        name, icon = icons[app_id]
        with open(path, "w") as f:
            f.write(f"[Desktop Entry]\nType=Application\nName={name}\n"
                    f"Icon={icon}\nExec={CLIENT} {app_id}.desktop\n"
                    "Terminal=false\nNoDisplay=true\n"
                    f"StartupWMClass={window_id}\n{WINDOW_MARK}\n")
    rules = os.path.join(home, KWIN_RULES)
    if "logi-wheel-config" in icons and not os.path.lexists(rules):
        with open(rules, "w") as f:  # never over the user's own rules
            f.write(KWIN_RULE)


def make_menu(home, has_konsole):
    apps_dir = os.path.join(home, ".local/share/applications/batocera")
    icons_dir = os.path.join(home, ".local/share/icons/batocera-apps")
    for d in (apps_dir, icons_dir):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    terminal = os.path.join(home, ".local/share/applications", TERM_DESKTOP)
    if os.path.exists(terminal):
        os.unlink(terminal)  # rebuilt below if xterm is still allowed
    window_icons = {}
    for desktop, entry in f1_apps().items():
        app_id = desktop[:-len(".desktop")]
        icon = entry.get("Icon", "application-x-executable")
        icon_file = find_icon(icon)
        if icon_file:
            ext = os.path.splitext(icon_file)[1]
            shutil.copyfile(icon_file, os.path.join(icons_dir, app_id + ext))
            icon = f"/home/plasma/.local/share/icons/batocera-apps/{app_id}{ext}"
        window_icons[app_id] = (nice_name(entry.get("Name", app_id)), icon)
        if desktop == TERM_APP:
            # Batocera Terminal: on its own, so it can be pinned to the taskbar
            with open(terminal, "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=Batocera Terminal\n"
                        "GenericName=Root terminal on Batocera\n"
                        "Comment=Batocera's own shell, as root (F1's xterm)\n"
                        f"Icon={icon}\nExec={CLIENT} {desktop}\n"
                        "Terminal=false\nCategories=X-Batocera;System;\n"
                        "Keywords=xterm;terminal;shell;root;console;\n")
            continue
        with open(os.path.join(apps_dir, desktop), "w") as f:
            f.write("[Desktop Entry]\nType=Application\n"
                    f"Name={nice_name(entry.get('Name', app_id))}\n"
                    f"Comment=Batocera (F1 > Applications)\n"
                    f"Icon={icon}\n"
                    f"Exec={CLIENT} {desktop}\n"
                    "Terminal=false\nCategories=X-Batocera;\n")
    # Display Scale (KWin nested in labwc ignores System Settings' scale)
    with open(os.path.join(apps_dir, SCALE_DESKTOP), "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Display Scale\n"
                "Comment=Make Plasma bigger or smaller (System Settings' scale has no effect here)\n"
                "Icon=preferences-desktop-display\nExec=/usr/local/bin/batocera-settings display\n"
                "Terminal=false\nCategories=X-Batocera;Settings;\n"
                "Keywords=scale;scaling;zoom;size;dpi;display;\n")
    make_window_entries(home, window_icons)
    if has_konsole:
        # Konsole with its "Batocera (root)" profile, for those who prefer it
        with open(os.path.join(apps_dir, KONSOLE_DESKTOP), "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Batocera Shell (Konsole)\n"
                    "Comment=A root shell on Batocera in Konsole, over SSH (asks for Batocera's root password)\n"
                    "Icon=utilities-terminal\nExec=konsole --profile Batocera\n"
                    "Terminal=false\nCategories=X-Batocera;\n")

    # A "Batocera" folder in Plasma's app menu for them
    os.makedirs(os.path.join(home, ".local/share/desktop-directories"), exist_ok=True)
    with open(os.path.join(home, ".local/share/desktop-directories/batocera.directory"), "w") as f:
        f.write("[Desktop Entry]\nType=Directory\nName=Batocera\nIcon=applications-games\n")
    os.makedirs(os.path.join(home, ".config/menus/applications-merged"), exist_ok=True)
    with open(os.path.join(home, ".config/menus/applications-merged/batocera.menu"), "w") as f:
        f.write('<!DOCTYPE Menu PUBLIC "-//freedesktop//DTD Menu 1.0//EN"\n'
                ' "http://www.freedesktop.org/standards/menu-spec/1.0/menu.dtd">\n'
                "<Menu>\n  <Name>Applications</Name>\n  <Menu>\n    <Name>Batocera</Name>\n"
                "    <Directory>batocera.directory</Directory>\n"
                "    <Include><Category>X-Batocera</Category></Include>\n  </Menu>\n</Menu>\n")


def make_es_button(home):
    """The EmulationStation entry, and (until it has been pinned once) the
    autostart entry that pins it to the taskbar."""
    icon = "input-gaming"
    for logo in ES_LOGOS:
        if not os.path.isfile(logo):
            continue
        os.makedirs(os.path.join(home, os.path.dirname(ES_ICON)), exist_ok=True)
        target = os.path.join(home, ES_ICON)
        try:  # the logo is large; a smaller copy loads faster
            from PIL import Image
            with Image.open(logo) as im:
                im.thumbnail((256, 256))
                im.save(target, "PNG")
        except Exception:
            shutil.copyfile(logo, target)
        icon = "/home/plasma/" + ES_ICON
        break
    apps_dir = os.path.join(home, ".local/share/applications")
    os.makedirs(apps_dir, exist_ok=True)
    with open(os.path.join(apps_dir, ES_DESKTOP), "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=EmulationStation\n"
                "GenericName=Return to EmulationStation\n"
                "Comment=Return to EmulationStation\n"
                f"Icon={icon}\nExec={ES_EXIT}\nTerminal=false\n"
                "Categories=X-Batocera;Game;\n")
    # Pinned once each: EmulationStation, then Batocera Terminal (added
    # later, so installs that already pinned EmulationStation get it too)
    autostart = os.path.join(home, ES_AUTOSTART)
    terminal = os.path.join(home, ".local/share/applications", TERM_DESKTOP)
    if os.path.exists(os.path.join(home, ES_PINNED)) and \
            (os.path.exists(os.path.join(home, TERM_PINNED)) or not os.path.exists(terminal)):
        if os.path.exists(autostart):
            os.unlink(autostart)
        return
    os.makedirs(os.path.dirname(autostart), exist_ok=True)
    with open(autostart, "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Pin EmulationStation to the taskbar\n"
                f"Exec={ES_PIN}\nNoDisplay=true\nX-KDE-autostart-phase=2\n")


# Plasma script: pins the launchers in PIN (a list, filled in by the pin
# command) in every task manager on the panels, keeping ORDER: EmulationStation
# first, Batocera Terminal right after it. Prints how many it changed.
PIN_SCRIPT = """var ORDER = ["applications:%s", "applications:%s"], PIN = @PIN@, n = 0;
panels().forEach(function (panel) {
    panel.widgets().forEach(function (w) {
        if (w.type != "org.kde.plasma.icontasks" && w.type != "org.kde.plasma.taskmanager") return;
        w.currentConfigGroup = ["General"];
        var l = w.readConfig("launchers", []);
        if (typeof l == "string") l = l ? l.split(",") : [];
        l = l.filter(function (x) { return PIN.indexOf(x) < 0; });
        ORDER.forEach(function (id, i) {
            if (PIN.indexOf(id) < 0) return;
            var pos = 0;
            for (var j = i - 1; j >= 0; j--) {
                var k = l.indexOf(ORDER[j]);
                if (k >= 0) { pos = k + 1; break; }
            }
            l.splice(pos, 0, id);
        });
        w.writeConfig("launchers", l);
        n++;
    });
});
print(n);""" % (ES_DESKTOP, TERM_DESKTOP)


def make_es_commands(root):
    """Inside the container: the button's command, and the one that pins it."""
    with open(root + ES_EXIT, "w") as f:
        f.write("#!/bin/sh\n"
                "# \"EmulationStation\" in Plasma's taskbar: ends the session straight away,\n"
                "# like logging out without the confirmation. kdeplasma-launch.sh then\n"
                "# cleans up and EmulationStation returns.\n"
                "qdbus6 org.kde.Shutdown /Shutdown org.kde.Shutdown.logout 2>/dev/null \\\n"
                "    || pkill -TERM -f '^/usr/bin/startplasma-waylan[d]'\n")
    os.chmod(root + ES_EXIT, 0o755)
    with open(root + ES_PIN, "w") as f:
        f.write("#!/bin/sh\n"
                "# Pins \"EmulationStation\" at the start of Plasma's taskbar and \"Batocera\n"
                "# Terminal\" after it, each once: run at login (autostart) until it has\n"
                "# worked. Unpinned later, they stay unpinned.\n"
                'pin=""; markers=""\n'
                f'if [ ! -e "$HOME/{ES_PINNED}" ]; then\n'
                f'    pin="\\"applications:{ES_DESKTOP}\\""; markers="$HOME/{ES_PINNED}"\n'
                "fi\n"
                f'if [ ! -e "$HOME/{TERM_PINNED}" ] && [ -e "$HOME/.local/share/applications/{TERM_DESKTOP}" ]; then\n'
                f'    pin="${{pin:+$pin, }}\\"applications:{TERM_DESKTOP}\\""; markers="$markers $HOME/{TERM_PINNED}"\n'
                "fi\n"
                f'[ -z "$pin" ] && {{ rm -f "$HOME/{ES_AUTOSTART}"; exit 0; }}\n'
                f"script=$(cat <<'EOF'\n{PIN_SCRIPT}\nEOF\n)\n"
                'script=$(printf "%s" "$script" | sed "s|@PIN@|[$pin]|")\n'
                "for _ in $(seq 1 30); do\n"
                '    n=$(qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "$script" 2>/dev/null)\n'
                '    if [ "${n:-0}" -gt 0 ] 2>/dev/null; then\n'
                f'        touch $markers; rm -f "$HOME/{ES_AUTOSTART}"; exit 0\n'
                "    fi\n"
                "    sleep 2\n"
                "done\n")
    os.chmod(root + ES_PIN, 0o755)
    with open(root + ROOT_SHELL, "w") as f:
        f.write(ROOT_SHELL_SCRIPT)
    os.chmod(root + ROOT_SHELL, 0o755)


# Konsole's "Batocera (root)" profile runs this inside the container: Batocera's
# own shell, as root, through Batocera's SSH server (same network as Plasma).
ROOT_SHELL_SCRIPT = """#!/bin/bash
# A root shell on Batocera itself (not Plasma's Arch Linux), over SSH.
# Konsole's "Batocera (root)" profile and "Batocera Shell (Konsole)" run it.
pause() { echo; read -rp "Press Enter to close." _; exit 1; }
if ! command -v ssh >/dev/null; then
    echo "SSH is not installed in Plasma yet: reinstall KDE Plasma Desktop from BUA."
    echo "Batocera Terminal (in the taskbar, or Batocera in the app menu) works meanwhile."
    pause
fi
mkdir -p "$HOME/.ssh"
echo "Batocera root shell. Password: Batocera's root password (\\"linux\\" unless you changed it)."
ssh -t -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$HOME/.ssh/known_hosts_batocera" \\
    -o LogLevel=ERROR root@127.0.0.1
if [ $? -eq 255 ]; then
    echo
    echo "Could not log in to Batocera over SSH. SSH has to be on (it is unless"
    echo "system.ssh.enabled=0 is in batocera.conf), with the right root password."
    echo "Batocera Terminal (in the taskbar, or Batocera in the app menu) needs neither."
    pause
fi
"""

# Konsole's own shell (Arch Linux, as plasma): says so when it opens, and
# points the way when a Batocera command is typed in it
BASHRC_BLOCK = """%s
# Added by KDE Plasma Desktop (BUA); rewritten at every Plasma start.
if [[ $- == *i* ]] && [ -z "$BUA_SHELL_NOTE" ]; then
    export BUA_SHELL_NOTE=1
    printf '\\e[2mThis is Plasma'"'"'s own Linux (Arch), as user plasma: Batocera'"'"'s commands are not here.\\n'
    printf 'For a root shell on Batocera: Batocera Terminal in the taskbar, or Konsole > File > New Tab > Batocera (root).\\e[0m\\n'
fi
command_not_found_handle() {
    case "$1" in
        batocera-*|emulationstation|es-*|evmapy|retroarch|curl-bua|bua|shutdown|reboot|poweroff|mount|umount|fdisk|lsblk)
            echo "$1 is not in Plasma's Linux. Run it in Batocera Terminal (taskbar) or Konsole's Batocera (root) profile." >&2 ;;
        *)
            echo "bash: $1: command not found" >&2 ;;
    esac
    return 127
}
%s
""" % (BASHRC_START, BASHRC_END)


def make_konsole(home):
    """Konsole's "Batocera (root)" profile, and the note in its own shell.
    Leaves the default profile as it is."""
    profile = os.path.join(home, KONSOLE_PROFILE)
    os.makedirs(os.path.dirname(profile), exist_ok=True)
    with open(profile, "w") as f:
        f.write("[General]\nName=Batocera (root)\n"
                f"Command={ROOT_SHELL}\nIcon=utilities-terminal\n"
                "Parent=FALLBACK/\nLocalTabTitleFormat=Batocera (root)\n"
                "RemoteTabTitleFormat=Batocera (root)\n")
    bashrc = os.path.join(home, BASHRC)
    text = open(bashrc).read() if os.path.exists(bashrc) else ""
    text = re.sub(r"\n?%s\n.*?%s\n" % (re.escape(BASHRC_START), re.escape(BASHRC_END)), "\n",
                  text, flags=re.S).rstrip("\n")
    with open(bashrc, "w") as f:
        f.write((text + "\n\n" if text else "") + BASHRC_BLOCK)


def make_client(root):
    """The command the menu entries run inside the container."""
    path = root + CLIENT
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("#!/bin/sh\n"
                "# Asks Batocera to start one of its F1 apps: a request in fileactions.py's\n"
                "# pipe, which runs start_app() in kdeplasma-apps.py\n"
                f"pipe={REQUESTS}\n"
                '[ -p "$pipe" ] || exit 1\n'
                'printf \'{"app": "%s"}\\n\' "$1" | timeout 5 tee "$pipe" >/dev/null\n')
    os.chmod(path, 0o755)


def newest(pattern):
    found = sorted(glob.glob(pattern), key=os.path.getmtime)
    return found[-1] if found else None


def start_app(desktop, root, log):
    entry = read_entry(os.path.join(APPS_DIR, desktop))
    if not entry:
        print(f"refused: {desktop} is not in F1 > Applications (or is a root terminal)", file=log, flush=True)
        return
    # Field codes (%f, %U...) are for files; F1 starts the apps without any
    args = [a for a in shlex.split(entry["Exec"]) if not re.fullmatch(r"%[a-zA-Z%]", a)]
    if entry.get("Terminal", "").lower() == "true":
        # A console program: in Batocera's xterm, as F1 runs it
        args = ["xterm", "-fs", "14", "-fg", "white", "-bg", "black", "-fa", "Monospace",
                "-en", "UTF-8", "-sb", "-rightbar", "-e"] + args
    env = dict(os.environ)
    # Show the window inside Plasma: KWin's Wayland socket and its Xwayland
    runtime = os.path.join(root, "run/user/1000")
    wayland = newest(os.path.join(runtime, "wayland-[0-9]"))
    xsock = newest(os.path.join(root, "tmp/.X11-unix/X[0-9]*"))
    xauth = newest(os.path.join(runtime, "xauth_*"))
    if wayland:
        env["WAYLAND_DISPLAY"] = wayland
    if xsock:
        env["DISPLAY"] = ":" + os.path.basename(xsock)[1:]
    if xauth:
        env["XAUTHORITY"] = xauth
    # Apps started through batocera-launch (RPCS3, shadPS4 settings...) read
    # the screen mode with wlr-randr, which only labwc answers. A wlr-randr
    # that always asks labwc, first on the PATH, keeps that working while the
    # app's window still opens inside Plasma.
    env["PATH"] = HOST_BIN + ":" + env.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")
    print(f"starting {desktop}: {args}", file=log, flush=True)
    try:
        subprocess.Popen(args, env=env, cwd=env.get("HOME", "/userdata/system"),
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         start_new_session=True, close_fds=True)
    except OSError as e:
        print(f"failed to start {desktop}: {e}", file=log, flush=True)


def saved_scale():
    try:
        with open(SCALE_FILE) as f:
            value = f.read().strip()
    except OSError:
        return None
    return value if value in SCALES else None


def labwc_outputs():
    """labwc's enabled outputs and their scales: {name: scale}."""
    env = dict(os.environ, WAYLAND_DISPLAY="wayland-0", XDG_RUNTIME_DIR="/var/run")
    try:
        out = subprocess.run(["wlr-randr", "--json"], env=env, capture_output=True, text=True, timeout=10).stdout
        return {o["name"]: o.get("scale", 1) for o in json.loads(out) if o.get("enabled")}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def set_labwc_scale(scales):
    """scales: {output name: scale}"""
    env = dict(os.environ, WAYLAND_DISPLAY="wayland-0", XDG_RUNTIME_DIR="/var/run")
    for name, value in scales.items():
        subprocess.run(["wlr-randr", "--output", name, "--scale", str(value)], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)


def scale_apply():
    """Before Plasma starts: note labwc's scales, then use the saved one."""
    outputs = labwc_outputs()
    if not os.path.exists(SCALE_ORIG):  # kept from a crashed session otherwise
        with open(SCALE_ORIG, "w") as f:
            json.dump(outputs, f)
    value = saved_scale()
    if value:
        set_labwc_scale({name: value for name in outputs})


def scale_restore():
    """After Plasma exits: labwc's (EmulationStation's) own scales again."""
    try:
        with open(SCALE_ORIG) as f:
            orig = json.load(f)
    except (OSError, ValueError):
        return
    set_labwc_scale(orig)
    try:
        os.unlink(SCALE_ORIG)
    except OSError:
        pass


def change_scale(value):
    """A scale chosen in Batocera Settings: applied now, kept for next time."""
    os.makedirs(os.path.dirname(SCALE_FILE), exist_ok=True)
    with open(SCALE_FILE, "w") as f:
        f.write(value + "\n")
    set_labwc_scale({name: value for name in labwc_outputs()})


def make_host_bin():
    """Batocera-side tools that must talk to labwc, not to Plasma's KWin."""
    os.makedirs(HOST_BIN, exist_ok=True)
    wrapper = os.path.join(HOST_BIN, "wlr-randr")
    with open(wrapper, "w") as f:
        f.write("#!/bin/sh\n# The screen belongs to labwc (see kdeplasma-apps.py)\n"
                "WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/var/run exec /usr/bin/wlr-randr \"$@\"\n")
    os.chmod(wrapper, 0o755)


if __name__ == "__main__":
    if sys.argv[1] == "menu":
        home = sys.argv[2]
        root = os.path.dirname(os.path.dirname(home.rstrip("/")))
        make_client(root)
        make_es_commands(root)
        has_konsole = os.path.exists(root + "/usr/bin/konsole")
        # The menu goes in plasma's home: write it as plasma, never as root,
        # so a link a program in Plasma put there cannot redirect the writes.
        # Relative paths: plasma cannot reach its home through the add-on's
        # folder, which only root may open.
        os.chdir(home)
        if os.getuid() == 0:
            os.setgroups([])
            os.setgid(1000)
            os.setuid(1000)
        make_menu(".", has_konsole)
        make_es_button(".")
        make_konsole(".")
    elif sys.argv[1] == "scale":
        if sys.argv[2] == "apply":
            scale_apply()
        elif sys.argv[2] == "restore":
            scale_restore()
        elif sys.argv[2] == "set" and sys.argv[3] in SCALES:
            change_scale(sys.argv[3])
