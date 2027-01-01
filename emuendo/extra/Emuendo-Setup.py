#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Emuendo invitation for 
================================
Private Switch online (Mario Kart 8 Deluxe, Smash Ultimate, Splatoon 2) with your friend's Emuendo server.

Run it:
  Windows : double-click this file (needs Python 3 from python.org or the Microsoft Store)
  Linux   : python3 "this file"
  Batocera: python3 "this file"   (over SSH)
  macOS   : python3 "this file"   (in Terminal)

What it does, after you pick your system:
  1. Checks that Ryujinx is already installed (it stops if it is not).
  2. Accepts this invitation, so the server lets your internet address in.
  3. Updates Ryujinx to the Emuendo build (your old copy is backed up, games/saves/keys untouched).
  4. Trusts the server's certificate and points Ryujinx at the server.
  5. Starts a small background helper that connects you to the other players
     (no router or port changes needed).
  6. Sets your player name and tests the connection.

Something not working later? Run it again and pick 5) Check & fix: it repairs what it can and
writes a report you can send to the host.

This file is a personal invitation for . Do not share it: the code inside is what lets you in.
"""
import base64
import datetime
import fnmatch
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

SERVER_IP = "emuendo.duckdns.org"
NAT_IP = "127.0.0.1"  # NAT check 2 is answered on this machine by the local helper
HOME_IP = ""  # the server's address on the host's own home network
HOME_GAME_IP = ""  # second home address, used by the game itself at home
GAME_IP = None  # where the game connects (set by choose_server)
INVITE = ""
PLAYER = ""
# The general "Emuendo Setup" file has no code built in: the player asks for an invite (or types
# the code from their email), and it's remembered on this device for next time.
GENERAL_SETUP = not INVITE
GAME_HOST = "g2b309e01-lp1.s.n.srv.nintendo.net"
CA_PEM = """"""
# The BUA edition (tools/make_bua.py) is the copy kept in the Batocera Unofficial Add-ons repo. It sets
# nothing up but this device's invite and Emuendo's own Ryujinx settings: BUA's installer puts the
# Emuendo Ryujinx build in BUA_ADDON and adds "Emuendo: NetPlay" to the Switch emulators, and
# emuendo_launch.py (next to this file) points it at the server while a game runs. It gets the server's
# certificate and home addresses from the server as data (/emuendo/client-config), never code.
BUA_EDITION = True  # Emuendo 0.23.0, BUA edition
BUA_ADDON = "/userdata/system/add-ons/emuendo"
BUA_HOME = "/userdata/system/configs/emuendo/Ryujinx"  # Emuendo's own Ryujinx settings
OVERRIDE_NAME = "nextendo_server_override.json"
BUILD_MARKER = "emuendo-build.txt"  # written next to the Ryujinx program: which Emuendo build is installed
WIZARD_FLAG = "nextendo_setup_done"  # this Ryujinx build shows its first-start wizard until this exists
ONLINE_TITLES = {"0100152000022000": "Mario Kart 8 Deluxe", "01006a800016e000": "Super Smash Bros. Ultimate",
                 "01003bc0000a0000": "Splatoon 2"}
BACKUP_TAG = ".emuendo-backup"

HOME = os.path.expanduser("~")

SYSTEMS = [
    ("windows", "Windows"),
    ("batocera", "Batocera"),
    ("linux", "Linux desktop"),
    ("macos", "macOS"),
]


# ------------------------------------------------------------------ output

REPORT = []


def say(msg=""):
    REPORT.append(str(msg))
    if say_hook:
        say_hook(str(msg))
    print(msg, flush=True)


def ok(msg):
    say("  OK    " + msg)


def bad(msg):
    say("  FAIL  " + msg)


def note(msg):
    say("        " + msg)


class Stop(Exception):
    """Stops the updater with a message (nothing more is changed)."""


def ask(prompt, default=""):
    if ask_hook:
        return ask_hook(prompt, default)
    try:
        ans = input(prompt).strip().strip('"').strip("'")
    except EOFError:
        ans = ""
    return ans or default


# ------------------------------------------------------------------ server

def ssl_context():
    # Emuendo's own certificate, plus the normal ones: the server's short name has a real certificate.
    ctx = ssl.create_default_context()
    if CA_PEM.strip():
        ctx.load_verify_locations(cadata=CA_PEM)
    ctx.check_hostname = True
    return ctx


def api(path, data=None, timeout=20):
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request("https://%s%s" % (SERVER_IP, path), data=body, method="POST" if body else "GET")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Emuendo-Invite", INVITE)
    with urllib.request.urlopen(req, context=ssl_context(), timeout=timeout) as r:
        return json.loads(r.read().decode())


def tls_ok(ip, timeout):
    try:
        with socket.create_connection((ip, 443), timeout=timeout) as s:
            with ssl_context().wrap_socket(s, server_hostname=ip):
                return True
    except (OSError, ssl.SSLError):
        return False


def choose_server():
    """On the host's own home network, use the server's home address; everywhere else, the public one.
    At home the game itself uses the server's second address: the host's router forwards the game ports
    of the first address to the internet, and some routers then swallow home traffic to those ports."""
    global SERVER_IP, GAME_IP
    if HOME_IP and HOME_IP == SERVER_IP:
        # Already switched to the home address earlier in this run: keep the game on the second one.
        GAME_IP = HOME_GAME_IP or HOME_IP
    elif HOME_IP and tls_ok(HOME_IP, 1.5):
        SERVER_IP = HOME_IP
        GAME_IP = HOME_GAME_IP or HOME_IP
        ok("You're on the host's home network - using the server at %s" % GAME_IP)
    else:
        GAME_IP = server_address()


def server_address():
    """The server's IP address. With a short name (emuendo.duckdns.org) it's looked up each time,
    so a changed home IP is followed."""
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", SERVER_IP):
        return SERVER_IP
    try:
        return socket.gethostbyname(SERVER_IP)
    except OSError:
        raise Stop("Could not look up the server's name %s. Check your internet connection." % SERVER_IP)


def game_ip():
    return GAME_IP or server_address()


# ------------------------------------------------------------------ hosts file + Batocera Switch settings

def hosts_path(system):
    if system == "windows":
        return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
    return "/etc/hosts"


BATO_CONF = "/userdata/system/batocera.conf"


def accept_invite():
    try:
        r = api("/emuendo/join", {"token": INVITE})
        if r.get("ok"):
            ok("Invitation accepted - your internet address %s is allowed in" % r.get("ip"))
            return True
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise Stop("The server did not accept this invitation (it may have been cancelled). Ask your friend for a new one.")
        if e.code == 429:
            raise Stop("Too many attempts. Ask your friend to restart the server, then try again.")
        raise Stop("The server answered with error %s." % e.code)
    except (urllib.error.URLError, OSError) as e:
        raise Stop("Could not reach the server at %s (%s). Is your friend's server running?" % (SERVER_IP, getattr(e, "reason", e)))
    raise Stop("The server did not confirm the invitation.")


# ------------------------------------------------------------------ finding Ryujinx

def find_files(roots, names, max_depth):
    found = []
    seen = set()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        base_depth = root.rstrip(os.sep).count(os.sep)
        for d, dirs, files in os.walk(root):
            if d.count(os.sep) - base_depth >= max_depth:
                dirs[:] = []
            dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("node_modules", "$Recycle.Bin", "Windows", "AppData", BACKUP_TAG)
                       and BACKUP_TAG not in x]
            for f in files:
                if any(fnmatch.fnmatch(f.lower(), n.lower()) for n in names):
                    p = os.path.join(d, f)
                    rp = os.path.realpath(p)
                    if rp not in seen:
                        seen.add(rp)
                        found.append(p)
    return found


def browse_available():
    return hasattr(getattr(ask_hook, "__self__", None), "on_browse")


def browse_places():
    """Where the file browser starts: drives on Windows, the usual top folders elsewhere."""
    if os.name == "nt":
        import string
        return [HOME] + ["%s:\\" % c for c in string.ascii_uppercase if os.path.isdir("%s:\\" % c)]
    places = []
    for p in (HOME, "/userdata", "/userdata/system", "/media", "/run/media", "/mnt", "/Volumes", "/Applications", "/"):
        if os.path.isdir(p) and p not in places:
            places.append(p)
    return places


def list_folder(path, patterns, dirs_ok=False):
    """One folder for the file browser: its subfolders and the files that match what we look for."""
    out = {"places": browse_places(), "path": "", "parent": "", "dirs": [], "files": [], "error": ""}
    if not path or not os.path.isdir(path):
        return out
    path = os.path.abspath(path)
    parent = os.path.dirname(path.rstrip("\\/")) or path
    out["path"], out["parent"] = path, ("" if os.path.normcase(parent) == os.path.normcase(path) else parent)
    match = lambda n: any(fnmatch.fnmatch(n.lower(), p.lower()) for p in patterns)
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name.lower())
    except OSError as e:
        out["error"] = "Can't open this folder (%s)." % (e.strerror or e)
        return out
    for e in entries:
        if e.name.startswith(".") or e.name.startswith("$"):
            continue
        try:
            is_dir = e.is_dir()
        except OSError:
            continue
        if is_dir and dirs_ok and match(e.name):
            out["files"].append({"name": e.name, "path": e.path})
        elif is_dir and len(out["dirs"]) < 1500:
            out["dirs"].append({"name": e.name, "path": e.path})
        elif not is_dir and match(e.name):
            out["files"].append({"name": e.name, "path": e.path})
    return out


def browse_for(what, patterns, start=None, dirs_ok=False):
    """The wizard's file browser (a typed path in the text version)."""
    if browse_available() and patterns:
        return ask_hook.__self__.on_browse(what, patterns, start, dirs_ok)
    typed = ask("  Paste the full path of your %s (or press Enter to stop): " % what)
    return typed if typed and os.path.exists(typed) else None


def choose_path(found, what, patterns=None, start=None, dirs_ok=False):
    other = "browse" if browse_available() and patterns else "type a path"
    if len(found) == 1:
        say("  Found %s: %s" % (what, found[0]))
        if ask("  Use this one? [Y/n] (n to %s) " % other, "y").lower().startswith("y"):
            return found[0]
    elif found:
        say("  Found more than one %s:" % what)
        for i, p in enumerate(found, 1):
            say("    %d) %s" % (i, p))
        pick = ask("  Which one? (number, or Enter to %s) " % other)
        if pick.isdigit() and 1 <= int(pick) <= len(found):
            return found[int(pick) - 1]
    if browse_available() and patterns:
        if not found:
            say("  %s wasn't found automatically. Find it with the file browser." % what)
        return browse_for(what, patterns, start or (os.path.dirname(found[0]) if found else None), dirs_ok)
    typed = ask("  Paste the full path of your %s (or press Enter to stop): " % what)
    if typed and os.path.exists(typed):
        return typed
    return None


def find_windows():
    names = ["Ryujinx.exe"]
    roots = [os.path.join(HOME, x) for x in ("Desktop", "Downloads", "Documents", "Games", "OneDrive", "Emulation",
                                              "scoop" + os.sep + "apps", "AppData" + os.sep + "Roaming" + os.sep + "EmuDeck")]
    roots += [os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""),
              "C:\\Ryujinx", "C:\\Games", "C:\\Emulators", "C:\\Emulation", "D:\\", "E:\\", "F:\\"]
    say("  Looking for Ryujinx.exe ...")
    exe = choose_path(find_files(roots, names, 4), "Ryujinx.exe", names)
    if not exe:
        raise Stop("Ryujinx is not installed (Ryujinx.exe not found). Install Ryujinx first, then run this again.")
    return os.path.dirname(exe) if exe.lower().endswith(".exe") else exe


def find_batocera():
    if BUA_EDITION:
        L = bua_launch()
        if not os.path.isfile(L.BUILD_EXE):
            raise Stop("The Emuendo Ryujinx build is missing. Install Emuendo again from BUA.")
        ok("Emuendo Ryujinx %s: %s" % (L.build_version() or "", L.BUILD))
        return L.BUILD


def find_linux():
    try:
        out = subprocess.run(["flatpak", "list", "--app"], capture_output=True, text=True, timeout=10).stdout.lower()
        if "ryujinx" in out:
            note("Note: your Flatpak Ryujinx can't be updated by this file; the Emuendo build is installed next to it.")
            return "flatpak"
    except (OSError, subprocess.SubprocessError):
        pass
    roots = [HOME, os.path.join(HOME, "Applications"), os.path.join(HOME, "Emulation"), "/opt", "/usr/local", "/usr/share",
             "/run/media", "/media"]
    say("  Looking for Ryujinx ...")
    found = find_files(roots, ["Ryujinx", "Ryujinx*.AppImage", "ryujinx*.AppImage", "ryujinx*.appimage"], 4)
    found = [p for p in found if os.access(p, os.X_OK) or p.lower().endswith(".appimage")]
    # Don't offer our own side-by-side copy as "your Ryujinx" when the regular one is there too.
    regular = [p for p in found if "Ryujinx-Emuendo" not in p]
    found = regular or found
    exe = choose_path(found, "Ryujinx program", ["Ryujinx", "Ryujinx*.AppImage"], HOME)
    if not exe:
        raise Stop("Ryujinx is not installed. Install Ryujinx first, then run this again.")
    return exe


def find_macos():
    for app in ("/Applications/Ryujinx.app", os.path.join(HOME, "Applications", "Ryujinx.app")):
        if os.path.isdir(app):
            ok("Found %s" % app)
            return app
    found = find_files([HOME, "/Applications"], ["Ryujinx"], 5)
    exe = choose_path([p for p in found if "/Contents/MacOS/" in p], "Ryujinx app", ["Ryujinx*.app"], "/Applications", dirs_ok=True)
    if not exe:
        raise Stop("Ryujinx is not installed (no Ryujinx.app found). Install Ryujinx first, then run this again.")
    return exe


# ------------------------------------------------------------------ making it runnable


def installed_build(install):
    try:
        with open(os.path.join(install, BUILD_MARKER)) as f:
            return f.read().strip()
    except (OSError, TypeError):
        return None


def has_keys(system, install):
    return any(os.path.isfile(os.path.join(d, "system", "prod.keys")) for d in data_dirs(system, install))


# ------------------------------------------------------------------ installing the build


# ------------------------------------------------------------------ certificate


def run(cmd, need_ok=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if need_ok and r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "").strip() or "command failed: %s" % cmd[0])
    return r


# ------------------------------------------------------------------ Ryujinx settings

def data_dirs(system, install):
    """Every folder this Ryujinx might read its settings from: the normal one first (always used,
    created if needed), then any other that exists (other add-ons, portable mode)."""
    import glob
    if system == "windows":
        main_dir = os.path.join(os.environ.get("APPDATA", HOME), "Ryujinx")
        extra = []
    elif system == "batocera" and BUA_EDITION:
        return [BUA_HOME]
    elif system == "batocera":
        main_dir = "/userdata/system/configs/Ryujinx"
        extra = glob.glob("/userdata/system/configs/*/Ryujinx")
    elif system == "macos":
        main_dir = os.path.join(HOME, "Library", "Application Support", "Ryujinx")
        extra = []
    else:
        main_dir = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "Ryujinx")
        extra = [os.path.join(HOME, ".config", "Ryujinx")]
    dirs = [main_dir] + [d for d in extra if os.path.isdir(d)]
    if install and os.path.isdir(install):
        for p in (os.path.join(install, "portable"), os.path.join(os.path.dirname(install.rstrip("/\\")), "portable")):
            if os.path.isdir(p):
                dirs.append(p)
    out = []
    for d in dirs:
        if os.path.realpath(d) not in [os.path.realpath(x) for x in out]:
            out.append(d)
    return out


# ------------------------------------------------------------------ username

MAX_NAME = 10  # Switch user names are at most 10 characters; that's what other players see
RESERVED_NAMES = ("ryuplayer", "emuendobot")  # Ryujinx's default user name, the server's bot


def profiles_file(system, install):
    """Ryujinx keeps its user profiles in <data folder>/system/Profiles.json.
    A portable install uses only its 'portable' folder, so that one wins."""
    dirs = data_dirs(system, install)
    for d in reversed(dirs):  # portable (last) first
        p = os.path.join(d, "system", "Profiles.json")
        if os.path.isfile(p):
            return p
    return None


def claim_username(name):
    """Asks the server for this username. True when it is now this invite's, False when another
    player has it. A server from before usernames: True (it can't check)."""
    try:
        r = api("/emuendo/username", {"name": name})
        return bool(r.get("ok"))
    except urllib.error.HTTPError as e:
        if e.code == 409:
            return False
        if e.code == 404:
            note("This server doesn't check usernames yet (ask your host to update it).")
            return True
        if e.code == 403:
            raise Stop("The server did not accept your invitation (it may have been cancelled). Ask your friend for a new one.")
        try:
            msg = json.loads(e.read().decode()).get("error")
        except Exception:
            msg = None
        raise Stop(msg or "The server answered with error %s." % e.code)
    except (urllib.error.URLError, OSError) as e:
        raise Stop("Could not reach the server at %s to check your username (%s). Try again when it is running."
                   % (SERVER_IP, getattr(e, "reason", e)))


COUNTRY_CODES = tuple("""AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW""".split())


def country_ok(code):
    code = (code or "").strip().upper()
    return code if code in COUNTRY_CODES else ""


def set_country(change=False):
    """The player's country, which games get from the player's account (Smash needs it to go
    online). Chosen when asking for an invite, otherwise here; kept on the server with the invite."""
    store = _store_read()
    saved = country_ok(store.get("country"))
    on_server = ""
    try:
        on_server = country_ok(api("/emuendo/whoami").get("country"))
    except Exception:
        pass
    if on_server and not change:
        if saved != on_server:
            store["country"] = on_server
            _store_write(store)
        ok("Your country is %s" % on_server)
        return on_server
    default = on_server or saved
    while True:
        gui = getattr(ask_hook, "__self__", None)
        if gui is not None and hasattr(gui, "on_country"):
            code = country_ok(gui.on_country("Your country (games show it to other players)", default))
        else:
            keep = ", Enter keeps %s" % default if default else ""
            code = country_ok(ask("  Your country, as two letters (US, CA, MX, GB, FR, DE, JP...%s): " % keep, default))
        if code:
            break
        say("  Please give your country as its two-letter code, for example US for the United States.")
    try:
        r = api("/emuendo/country", {"country": code})
    except urllib.error.HTTPError as e:
        if e.code == 404:
            note("This server doesn't keep countries yet (ask your host to update it).")
            r = {"ok": True}
        else:
            raise Stop("The server didn't take the country (%s)." % e)
    except (OSError, ValueError) as e:
        raise Stop("Could not reach the server at %s to save your country (%s). Try again when it is running." % (SERVER_IP, e))
    if not r.get("ok"):
        raise Stop(r.get("error") or "The server didn't take the country.")
    store = _store_read()
    if store.get("country") != code:
        store["country"] = code
        _store_write(store)
    ok("Your country is %s" % code)
    return code


def set_username(system, install):
    """The username: the name other players see in every Emuendo game, the same for all of them,
    and no other player on the server has it. The setup goes on only with one the server accepts.
    It becomes the name of the Ryujinx user you play as."""
    path = profiles_file(system, install)
    data = prof = None
    key, current = "name", ""
    if path:
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
            profiles = data.get("profiles") or data.get("Profiles") or []
            last = data.get("last_opened") or data.get("LastOpened") or ""
            uid = lambda p: (p.get("user_id") or p.get("UserId") or "").lower()
            prof = next((p for p in profiles if uid(p) == last.lower()), profiles[0] if len(profiles) == 1 else None)
            if prof is not None:
                key = "name" if "name" in prof else "Name"
                current = prof.get(key, "")
        except (OSError, ValueError):
            data = prof = None
    saved = _store_read().get("username") or ""
    suggestion = saved or (current if current.lower() not in RESERVED_NAMES else "")
    say("  Your username is the name other players see in every Emuendo game. Each player on the server has their own.")
    if current:
        say("  Right now it is: %s" % current)
    while True:
        keep = ", Enter keeps '%s'" % suggestion if suggestion else ""
        name = ask("  Username (up to %d characters%s): " % (MAX_NAME, keep), suggestion).strip()
        if not (1 <= len(name) <= MAX_NAME and all(c.isprintable() for c in name)):
            say("  Please use 1 to %d normal characters." % MAX_NAME)
            continue
        if name.lower() in RESERVED_NAMES:
            say("  '%s' can't be used. Please choose your own username." % name)
            continue
        if claim_username(name):
            break
        say("  The username %s is already taken. Please choose another one." % name)
        if suggestion == name:
            suggestion = ""
    store = _store_read()
    if store.get("username") != name:
        store["username"] = name
        _store_write(store)
    if prof is None:
        if path:
            note("Could not tell which Ryujinx user you play as; set its name to %s in Ryujinx (Options > Manage User Profiles)." % name)
        elif not BUA_EDITION:
            note("Ryujinx has no user yet. Start Ryujinx once, close it, then run this file again and choose 4) Change your username.")
        ok("Your username is %s" % name)
        return
    if prof.get(key) != name:
        try:
            shutil.copy2(path, path + BACKUP_TAG)
            prof[key] = name
            for k in ("last_modified_timestamp", "LastModifiedTimestamp"):
                if k in prof:
                    prof[k] = int(time.time())
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except OSError as e:
            note("Could not change the Ryujinx user's name (%s). Set it to %s in Ryujinx: Options > Manage User Profiles." % (e, name))
    ok("Your username is %s" % name)


def change_name_only():
    system = pick_system()
    install = None if BUA_EDITION else find_install(system)
    say("  (Close Ryujinx first - it overwrites its user list when it exits.)")
    if BUA_EDITION:
        bua_server_data()
    choose_server()
    set_username(system, install)
    set_country(change=True)


# ------------------------------------------------------------------ connection test

def test_connection():
    try:
        ctx = ssl_context()
        with socket.create_connection((SERVER_IP, 443), timeout=8) as s:
            with ctx.wrap_socket(s, server_hostname=GAME_HOST):
                pass
        ok("Game server %s answers" % SERVER_IP)
    except (OSError, ssl.SSLError) as e:
        bad("Game server %s does not answer (%s)" % (SERVER_IP, e))
    checks = [("NAT check 1 (server)", game_ip()), ("NAT check 2 (this machine)", "127.0.0.1")]
    for label, ip in checks:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(3)
        try:
            s.sendto(struct.pack(">IIII", 1, 0, 0, 0), (ip, 10025))
            data, _ = s.recvfrom(64)
            ok("%s answers" % label) if len(data) >= 16 else bad("%s gave a bad answer" % label)
        except OSError:
            bad("%s (%s, UDP 10025) does not answer" % (label, ip))
        finally:
            s.close()


# ------------------------------------------------------------------ main flows

def detect_system():
    if os.path.isdir("/userdata/system") and (os.path.exists("/usr/bin/batocera-version") or os.path.exists("/usr/bin/batocera-save-overlay")):
        return "batocera"
    s = platform.system()
    return {"Windows": "windows", "Darwin": "macos"}.get(s, "linux")


def pick_system():
    guess = detect_system()
    say("Which system is Ryujinx on?")
    for i, (key, label) in enumerate(SYSTEMS, 1):
        say("  %d) %s%s" % (i, label, "   <- this computer" if key == guess else ""))
    default = str([k for k, _ in SYSTEMS].index(guess) + 1)
    pick = ask("Choose 1-4 [%s]: " % default, default)
    if not pick.isdigit() or not 1 <= int(pick) <= 4:
        raise Stop("No system chosen.")
    system = SYSTEMS[int(pick) - 1][0]
    if system != guess:
        raise Stop("You picked %s, but this file is running on %s. Run it on the computer that has Ryujinx."
                   % (dict(SYSTEMS)[system], dict(SYSTEMS)[guess]))
    return system


def find_install(system):
    return {"windows": find_windows, "batocera": find_batocera, "linux": find_linux, "macos": find_macos}[system]()


def set_up():
    if BUA_EDITION:
        return bua_set_up()


def remove():
    if BUA_EDITION:
        return bua_remove()


def refresh_access():
    if BUA_EDITION:
        return bua_refresh_access()


def check_and_fix():
    if BUA_EDITION:
        return bua_check_and_fix()


def write_override(path):
    with open(path, "w") as f:
        json.dump({"Enabled": True, "ServerIp": game_ip(), "NatIp": NAT_IP}, f, indent=2)
        f.write("\n")


# ------------------------------------------------------------------ BUA edition (Batocera, BUA add-on)

def bua_launch():
    """emuendo_launch.py, installed next to this file by BUA: Emuendo's Ryujinx settings, the server
    line in /etc/hosts and the local NAT helper, the same way as when a game starts."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("emuendo_launch", os.path.join(BUA_ADDON, "emuendo_launch.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bua_server_data(refresh=False):
    """The server's certificate and home addresses, as data from the server, saved with the invite.
    Asked again once a day; without them the server is reached by its public name only."""
    global CA_PEM, HOME_IP, HOME_GAME_IP
    data = _store_read()
    sd = data.get("server_data") or {}
    if refresh or not sd.get("ca") or time.time() - sd.get("fetched", 0) > 86400:
        try:
            req = urllib.request.Request("https://%s/emuendo/client-config" % SERVER_IP)
            with urllib.request.urlopen(req, context=ssl.create_default_context(), timeout=20) as r:
                got = json.loads(r.read().decode())
            ip = lambda v: v if isinstance(v, str) and re.match(r"^(\d{1,3}\.){3}\d{1,3}$", v) else ""
            ca = got.get("ca") if isinstance(got.get("ca"), str) else ""
            if got.get("ok") and ca.strip().startswith("-----BEGIN CERTIFICATE-----"):
                sd = {"homeIp": ip(got.get("homeIp")), "homeGameIp": ip(got.get("homeGameIp")),
                      "ca": ca.strip(), "fetched": time.time()}
                data["server_data"] = sd
                if SERVER_IP != sd["homeIp"]:
                    data["server"] = SERVER_IP
                _store_write(data)
        except (OSError, ValueError):
            pass
    CA_PEM = sd.get("ca", "")
    HOME_IP = sd.get("homeIp", "")
    HOME_GAME_IP = sd.get("homeGameIp", "")


def bua_settings(L):
    """Emuendo's own Ryujinx settings (configs/emuendo), pointed at the server."""
    L.prepare()
    L.write_override(game_ip())
    ok("Emuendo's Ryujinx settings: %s (saves, firmware, updates and DLC shared with Ryujinx)" % BUA_HOME)
    if L.add_emulator():
        note("Emuendo: NetPlay was added back to the Switch emulators. Restart EmulationStation to see it.")
    else:
        ok("Emuendo: NetPlay is in the Switch emulators")
    if not has_keys("batocera", None):
        note("No Switch keys yet: put prod.keys in /userdata/bios/switch (games won't start without them).")


def bua_pick_games():
    """Offers to start the online games found in the Switch roms with Emuendo."""
    L = bua_launch()
    changed = False
    for path, title in L.online_games(ONLINE_TITLES):
        if L.game_emulator(path) == L.ES_NAME:
            ok("%s starts with Emuendo" % title)
            continue
        if ask("  Start %s with Emuendo from now on? [Y/n] " % title, "y").lower().startswith("n"):
            note("%s: pick Emuendo yourself in the game's Advanced options > Emulator when you want to play online." % title)
            continue
        L.set_game_emulator(path)
        ok("%s now starts with Emuendo (change it in the game's Advanced options > Emulator)" % title)
        changed = True
    if changed:
        # Batocera reads the game's emulator from batocera.conf when the game starts, so this works
        # straight away; EmulationStation's menu reads the file only when it starts.
        note("Games start with Emuendo straight away. EmulationStation's game options show it after its next restart.")


def bua_test(L):
    helper = L.start_helper(L.helper_settings(SERVER_IP, game_ip(), INVITE, CA_PEM), wait=10)
    try:
        test_connection()
    finally:
        L.stop_helper(helper)


def player_name():
    """The name to greet the player by: their username, else (setups from before usernames)
    their invite's name."""
    return _store_read().get("username") or PLAYER


def bua_set_up():
    say("\nStep 1/6  Checking the Emuendo Ryujinx build")
    L = bua_launch()
    find_batocera()
    if not os.path.isfile(L.SWITCH_CONFIG):
        raise Stop("The Switch add-on isn't installed. Install Switch from BUA, then install Emuendo again.")
    say("\nStep 2/6  Accepting the invitation")
    bua_server_data(refresh=True)
    choose_server()
    accept_invite()
    say("\nStep 3/6  Emuendo's Ryujinx settings")
    bua_settings(L)
    say("\nStep 4/6  Choosing your username and country")
    set_username("batocera", None)
    set_country()
    say("\nStep 5/6  Online games")
    bua_pick_games()
    say("\nStep 6/6  Testing the connection")
    bua_test(L)
    say("\nAll set, %s. Start Mario Kart 8 Deluxe, Smash or Splatoon 2 with the Emuendo emulator and go online." % player_name())


def bua_check_and_fix():
    say("\n[1] Emuendo Ryujinx build")
    L = bua_launch()
    find_batocera()
    say("\n[2] Your access to the server")
    bua_server_data(refresh=True)
    choose_server()
    accept_invite()
    say("\n[3] Emuendo's Ryujinx settings")
    bua_settings(L)
    say("\n[4] Online games")
    for path, title in L.online_games(ONLINE_TITLES):
        if L.game_emulator(path) == L.ES_NAME:
            ok("%s starts with Emuendo" % title)
        else:
            note("%s starts with %s, not Emuendo (Advanced options > Emulator)" % (title, L.game_emulator(path) or "the Switch default"))
    say("\n[5] Connection test")
    bua_test(L)


def bua_refresh_access():
    bua_server_data(refresh=True)
    choose_server()
    accept_invite()
    bua_launch().write_override(game_ip())
    ok("Emuendo's Ryujinx settings updated")


def bua_remove():
    """Forgets this device's invite. Emuendo itself is removed with BUA's uninstaller."""
    L = bua_launch()
    L.write_override(None)
    path = invite_store()
    if os.path.exists(path):
        os.remove(path)
        ok("This device's invite is forgotten (%s)" % path)
    say("To remove Emuendo itself (the Emuendo emulator and its Ryujinx), uninstall it in BUA.")


# ------------------------------------------------------------------ local NAT helper

WIN_TASK = "Emuendo Local NAT Helper"


def helper_dir(system):
    if system == "batocera":
        return "/userdata/system/emuendo"
    if system == "windows":
        return os.path.join(os.environ.get("APPDATA", HOME), "Emuendo")
    if system == "macos":
        return os.path.join(HOME, "Library", "Application Support", "Emuendo")
    return os.path.join(HOME, ".local", "share", "emuendo")


# ------------------------------------------------------------------ invite requests (general setup file)

AGREEMENT_QUESTIONS = [
    ("ownGame", "Do you affirm you are using a copy of your own purchased game?"),
    ("familyOnly", "Do you confirm you will only use this server for friends and family who want to continue "
                   "playing their already purchased games, and not for commercial use?"),
    ("banOk", "Do you accept that violating these rules will result in a permanent ban from the server?"),
]


def invite_store():
    if BUA_EDITION:
        return os.path.join(BUA_ADDON, "invite.json")


def _store_read():
    paths = [invite_store()]
    if BUA_EDITION:
        paths.append("/userdata/system/emuendo-invite.json")  # an earlier setup's, before the BUA edition
    for path in paths:
        try:
            with open(path) as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return {}


def _store_write(data):
    path = invite_store()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    if os.name != "nt":
        os.chmod(path, 0o600)


def code_from_earlier_setup():
    """Players who set up with a personal invite file before have its code in the background
    helper's settings; the general setup (Ports, the download link) can pick it up from there."""
    try:
        here = [detect_system()]
    except Exception:
        here = []
    seen = []
    for system in here + ["batocera", "windows", "macos", "linux"]:
        folder = helper_dir(system)
        if folder in seen:
            continue
        seen.append(folder)
        try:
            with open(os.path.join(folder, "local_nat.json")) as f:
                token = json.load(f).get("token")
            if token:
                return token
        except (OSError, ValueError, AttributeError):
            pass
    return None


def load_saved_invite():
    """General setup: use the code this device got earlier, if any - saved by this setup, or the
    code of a personal invite file used on this device before."""
    global INVITE, PLAYER
    if BUA_EDITION:
        bua_server_data()
    if GENERAL_SETUP and not INVITE:
        saved = _store_read()
        if saved.get("code"):
            INVITE, PLAYER = saved["code"], saved.get("name", "")
            return
        token = code_from_earlier_setup()
        if token:
            try:
                use_invite_code(token)  # checks it with the server, gets the name, saves it for next time
            except Exception:
                pass  # unreachable or no longer valid: the welcome page asks as usual


_server_picked = []


def _server_json(method, path, data=None, with_code=None):
    if not _server_picked:  # at the host's home, talk to the server's home address
        _server_picked.append(1)
        if HOME_IP and HOME_IP != SERVER_IP and tls_ok(HOME_IP, 1.5):
            choose_server()
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request("https://%s%s" % (SERVER_IP, path), data=body, method=method)
    req.add_header("Content-Type", "application/json")
    if with_code:
        req.add_header("X-Emuendo-Invite", with_code)
    try:
        with urllib.request.urlopen(req, context=ssl_context(), timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except ValueError:
            return {"ok": False, "error": "The server said %s." % e.code}
    except OSError as e:
        return {"ok": False, "error": "Could not reach the Emuendo server (%s)." % e}


def use_invite_code(code):
    """Checks a code with the server; on success it's this device's invite from now on."""
    global INVITE, PLAYER
    code = (code or "").strip()
    if not code:
        raise Stop("Please enter your invite code.")
    r = _server_json("GET", "/emuendo/whoami", with_code=code)
    if not r.get("ok"):
        raise Stop(r.get("error") or "That invite code is not valid.")
    INVITE, PLAYER = code, r["name"]
    data = _store_read()
    data.update({"code": code, "name": PLAYER})
    data.pop("request", None)
    _store_write(data)
    ok("Invite code accepted - welcome, %s" % PLAYER)
    return PLAYER


def request_invite(name, email, answers, lang="", country=""):
    if not all(answers.get(k) is True for k, _ in AGREEMENT_QUESTIONS):
        raise Stop("All three questions must be answered Yes to ask for an invite.")
    r = _server_json("POST", "/emuendo/request", {"name": name, "email": email, "answers": answers,
                                                  "country": country_ok(country),
                                                  "lang": lang or _store_read().get("lang", "")})
    if not r.get("ok"):
        raise Stop(r.get("error") or "The request didn't go through.")
    data = _store_read()
    data["request"] = {"id": r["id"], "key": r["key"], "email": email, "name": name}
    if country_ok(country):
        data["country"] = country_ok(country)
    _store_write(data)
    if r.get("auto"):
        ok("Request sent. Your invite code is on its way to %s." % email)
    else:
        ok("Request sent. The host approves requests by hand; your code will be emailed to %s." % email)
    return r


def request_status():
    """'pending', 'approved' (and the code is now in use here), 'denied', or None."""
    q = _store_read().get("request")
    if not q:
        return None, ""
    r = _server_json("GET", "/emuendo/request/%s?key=%s" % (q["id"], q["key"]))
    if not r.get("ok"):
        return None, r.get("error", "")
    if r.get("status") == "approved" and r.get("code"):
        use_invite_code(r["code"])
    return r.get("status"), r.get("reason") or ""


def general_gate_text():
    """Text version of the welcome screen for the general setup file."""
    say("=" * 52)
    say("  Welcome to Emuendo")
    say("=" * 52)
    status, reason = request_status()
    if status == "pending":
        say("  Your invite request is waiting for the host's approval.")
        say("  You'll get an email with your code. Run this again any time to check.")
    elif status == "denied":
        say("  Your last invite request was not approved%s." % (": " + reason if reason else ""))
    if INVITE:
        return True
    say("  1) Request an invite")
    say("  2) I have an invite code")
    choice = ask("Choose 1-2 [1]: ", "1")
    if choice == "2":
        use_invite_code(ask("  Invite code: ", ""))
        return True
    name = re.sub(r"[^A-Za-z0-9_-]", "", ask("  Your name (letters and numbers): ", ""))[:20]
    email = ask("  Your email (your invite code is sent here, and it stays linked to your invite): ", "").strip()
    answers = {}
    for key, question in AGREEMENT_QUESTIONS:
        answers[key] = ask("  %s [y/n] " % question, "").lower().startswith("y")
    if not all(answers.values()):
        raise Stop("All three must be answered yes to ask for an invite.")
    request_invite(name, email, answers)
    say("  Run this again after you get the email (or leave it and check later).")
    return False


# ------------------------------------------------------------------ bug reports

BUG_TEXT_LIMIT = 6 * 1024 * 1024  # per log file: the newest part is kept


def _redact(text):
    """Never let a report carry the invite code or account tokens."""
    if INVITE:
        text = text.replace(INVITE, "<invite code removed>")
    text = re.sub(r'("?(?:nex_token|token|multiplayer_ldn_passphrase|password)"?\s*[:=]\s*)("[^"]*"|\S+)', r"\1<removed>", text, flags=re.I)
    return text


def _read_tail(path, limit=BUG_TEXT_LIMIT):
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > limit:
                f.seek(size - limit)
            data = f.read()
        text = data.decode("utf-8", "replace").replace("\x00", "")
        if size > limit:
            text = "[... first %d MB left out ...]\n" % ((size - limit) // 1048576) + text
        return _redact(text)
    except OSError as e:
        return "(could not read %s: %s)" % (path, e)


def _cmd(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return _redact((r.stdout or "") + (r.stderr or "")).strip() or "(no output)"
    except (OSError, subprocess.SubprocessError) as e:
        return "(could not run %s: %s)" % (" ".join(cmd), e)


def collect_bug_report(description=""):
    """Gathers everything useful for finding a problem into one zip the player can keep or send.
    Leaves out keys, account tokens and the invite code."""
    import glob
    import zipfile
    system = detect_system()
    files = {}
    try:
        install = find_install(system)
    except Stop as e:
        install = None
        say("  Ryujinx: %s" % e)
    dirs = data_dirs(system, install if install not in (None, "flatpak") else None)
    say("  Collecting logs ...")

    # Ryujinx: newest logs, settings (without secrets), server address, which build
    for d in dirs:
        tag = d.strip("/\\").replace("/", "_").replace("\\", "_").replace(":", "")
        logs = sorted(glob_files(os.path.join(d, "Logs"), "*.log"), key=os.path.getmtime, reverse=True)[:3]
        for lp in logs:
            files["ryujinx-logs/%s/%s" % (tag, os.path.basename(lp))] = _read_tail(lp)
        for name in ("Config.json", OVERRIDE_NAME, WIZARD_FLAG):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                files["ryujinx-settings/%s/%s" % (tag, name)] = _read_tail(p, 2 * 1024 * 1024)
        files["ryujinx-settings/%s/has-keys.txt" % tag] = "prod.keys present: %s" % os.path.isfile(os.path.join(d, "system", "prod.keys"))
    if install and install != "flatpak" and os.path.isdir(install):
        listing = []
        for f in sorted(os.listdir(install))[:200]:
            p = os.path.join(install, f)
            try:
                st = os.lstat(p)
                listing.append("%s %10d %s" % (stat_mode(st.st_mode), st.st_size, f))
            except OSError:
                pass
        files["ryujinx-program-folder.txt"] = "%s\nEmuendo build: %s\n\n%s" % (install, installed_build(install), "\n".join(listing))

    # the background helper
    hd = helper_dir(system)
    if os.path.isfile(os.path.join(hd, "local_nat.log")):
        files["helper/local_nat.log"] = _read_tail(os.path.join(hd, "local_nat.log"))
    try:
        with open(hosts_path(system)) as f:
            files["network/hosts-lines.txt"] = "\n".join(l for l in f.read().splitlines() if "nextendo" in l or "emuendo" in l) or "(no Emuendo lines)"
    except OSError as e:
        files["network/hosts-lines.txt"] = "(could not read: %s)" % e

    # system specifics
    if system == "batocera":
        for name in ("es_launch_stdout.log", "es_launch_stderr.log", "es_log.txt"):
            p = os.path.join("/userdata/system/logs", name)
            if os.path.isfile(p):
                files["batocera/" + name] = _read_tail(p, 2 * 1024 * 1024)
        try:
            with open(BATO_CONF) as f:
                files["batocera/batocera.conf-switch.txt"] = "\n".join(l for l in f.read().splitlines() if l.startswith("switch"))
        except OSError:
            pass
        files["network/iptables-emuendo.txt"] = _cmd(["iptables", "-t", "nat", "-S", "EMUENDO"])
        if BUA_EDITION:
            # Emuendo's launcher and helper logs, and the setup's last runs (what it printed)
            for name in ("emuendo.log", "emuendo-helper.log"):
                files["emuendo/" + name] = _read_tail(os.path.join("/userdata/system/logs", name))
            for p in sorted(glob.glob(os.path.join(BUA_ADDON, "emuendo-report-*.txt")))[-3:]:
                files["emuendo/" + os.path.basename(p)] = _read_tail(p)
        else:
            files["batocera/emuendo-toggle.txt"] = _cmd(["python3", "/userdata/system/emuendo/emuendo_toggle.py", "status"])
        files["helper/service.txt"] = _cmd(["sh", "-c", "ls -la /userdata/system/services; batocera-services list 2>/dev/null; ps w | grep local_nat | grep -v grep"])
    elif system == "windows":
        files["helper/task.txt"] = _cmd(["schtasks", "/Query", "/TN", WIN_TASK, "/V", "/FO", "LIST"])
    elif system == "macos":
        files["helper/launchagent.txt"] = _cmd(["launchctl", "list"])
    else:
        files["helper/systemd.txt"] = _cmd(["systemctl", "--user", "status", "emuendo-localnat", "--no-pager"])
        files["network/iptables-emuendo.txt"] = _cmd(["sh", "-c", "iptables -t nat -S EMUENDO 2>&1 || sudo -n iptables -t nat -S EMUENDO 2>&1"])

    # a fresh connection test, and what this run of the setup printed
    start = len(REPORT)
    say("  Testing the connection ...")
    try:
        choose_server()
        if BUA_EDITION:
            bua_test(bua_launch())  # the helper runs only while a game (or this test) runs
        else:
            test_connection()
    except Exception as e:
        bad("Connection test could not run: %r" % (e,))
    summary = ["Emuendo bug report", "Player: %s" % PLAYER, "Server: %s" % SERVER_IP,
               "Made: %s" % time.strftime("%Y-%m-%d %H:%M:%S %z"), "System: %s (%s)" % (system, platform.platform()),
               "Python: %s" % sys.version.split()[0], "Ryujinx: %s" % install, "",
               "What happened (from the player):", description or "(not given)", "",
               "Connection test:"] + REPORT[start:]
    files["summary.txt"] = _redact("\n".join(summary))
    files["setup-output.txt"] = _redact("\n".join(REPORT[:start]))

    out_dir = report_folder(system)
    path = os.path.join(out_dir, "Emuendo-Bug-Report-%s-%s.zip" % (re.sub(r"[^A-Za-z0-9_-]", "", PLAYER) or "player", time.strftime("%Y%m%d-%H%M%S")))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    ok("Bug report saved: %s (%d files, %.1f MB)" % (path, len(files), os.path.getsize(path) / 1048576.0))
    return path


def glob_files(folder, pattern):
    import glob
    return [p for p in glob.glob(os.path.join(folder, pattern)) if os.path.isfile(p)]


def stat_mode(mode):
    import stat as st
    return st.filemode(mode)


def report_folder(system):
    """Where the bug report is saved: Downloads on a computer, the shared system folder on Batocera."""
    if system == "batocera":
        return "/userdata/system"
    for d in (os.path.join(HOME, "Downloads"), os.path.join(HOME, "Desktop")):
        if os.path.isdir(d):
            return d
    return os.path.dirname(os.path.abspath(__file__))


def send_bug_report(path, description=""):
    """Uploads the report to the Emuendo server with this invite. The server keeps it and passes it
    on to the host (GitHub and/or email) - nothing here needs a password for those."""
    with open(path, "rb") as f:
        data = f.read()
    req = urllib.request.Request("https://%s/emuendo/bugreport" % SERVER_IP, data=data, method="POST")
    req.add_header("Content-Type", "application/zip")
    req.add_header("X-Emuendo-Invite", INVITE)
    req.add_header("X-Emuendo-Filename", os.path.basename(path))
    req.add_header("X-Emuendo-Description", base64.b64encode(description.encode("utf-8")[:2000]).decode())
    try:
        with urllib.request.urlopen(req, context=ssl_context(), timeout=120) as r:
            res = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise Stop("The server refused the report (%s). Send the file to the host yourself: %s" % (e.code, path))
    except OSError as e:
        raise Stop("Could not reach the server (%s). Send the file to the host yourself: %s" % (e, path))
    if not res.get("ok"):
        raise Stop("The server couldn't take the report: %s" % res.get("error", "?"))
    ok("Sent to the host (report %s)" % res.get("id", "?"))
    for where, status in (res.get("forwarded") or {}).items():
        note("%s: %s" % (where, status))
    return res


def bug_report(send=None):
    """Text-mode: describe, collect, save, and (if wanted) send."""
    say("\nReport a problem")
    desc = ask("  What went wrong? (a few words, Enter to skip): ", "")
    path = collect_bug_report(desc)
    if send is None:
        send = not ask("  Send it to the host now? [Y/n] ", "y").lower().startswith("n")
    if send:
        send_bug_report(path, desc)
    else:
        say("  Not sent. You can send the file to the host yourself: %s" % path)
    return path


# ------------------------------------------------------------------ setup wizard (in a web browser)

WIZARD_PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Emuendo Setup</title><link rel="icon" type="image/png" href="data:image/png;base64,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"><style>
:root{--bg:#14161c;--panel:#1d2028;--line:#2c303b;--text:#e8e9ed;--dim:#9aa0ad;--acc:#e4402c;--ok:#3fbf6b;--bad:#e85b4f}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,Segoe UI,Roboto,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center}
.win{width:min(860px,100%);min-height:560px;background:var(--panel);border:1px solid var(--line);border-radius:14px;display:flex;overflow:hidden;box-shadow:0 20px 60px #0008}
.side{width:220px;background:#181a21;border-right:1px solid var(--line);padding:26px 18px}
.brand{font-weight:800;font-size:20px;letter-spacing:.5px;margin-bottom:22px;display:flex;align-items:center}.brand img{margin-right:10px;border-radius:8px}.brand span{color:var(--acc)}
.st{display:flex;gap:10px;align-items:center;padding:7px 4px;color:var(--dim);font-size:14px}.st b{width:22px;height:22px;border-radius:50%;border:1px solid var(--line);display:grid;place-items:center;font-size:12px;flex:none}
.st.on{color:var(--text)}.st.on b{border-color:var(--acc);color:var(--acc)}.st.done b{background:var(--ok);border-color:var(--ok);color:#fff}
.main{flex:1;padding:30px 34px;display:flex;flex-direction:column}h1{font-size:22px;margin:0 0 6px}p{color:var(--dim);margin:6px 0 14px}
.body{flex:1}.foot{display:flex;justify-content:flex-end;gap:10px;margin-top:20px;border-top:1px solid var(--line);padding-top:16px}
button{background:#2a2e39;color:var(--text);border:1px solid var(--line);border-radius:8px;padding:9px 18px;font:inherit;cursor:pointer}button.pri{background:var(--acc);border-color:var(--acc);color:#fff;font-weight:600}button:disabled{opacity:.45;cursor:default}
.opt{display:block;border:1px solid var(--line);border-radius:10px;padding:11px 14px;margin:8px 0;cursor:pointer}.opt:has(input:checked){border-color:var(--acc);background:#e4402c14}.opt small{display:block;color:var(--dim)}
.kv{display:grid;grid-template-columns:120px 1fr;gap:6px 12px;margin:14px 0}.kv div:nth-child(odd){color:var(--dim)}
.log{background:#101217;border:1px solid var(--line);border-radius:10px;padding:12px;height:270px;overflow:auto;font:12.5px/1.45 ui-monospace,Consolas,monospace;white-space:pre-wrap}
.log .ok{color:var(--ok)}.log .bad{color:var(--bad)}.log .hd{color:#fff;font-weight:700}
.bar{height:6px;background:#2a2e39;border-radius:3px;overflow:hidden;margin:6px 0 14px}.bar i{display:block;height:100%;background:var(--acc);width:0;transition:width .4s}
.q{border:1px solid var(--acc);border-radius:10px;padding:14px;margin-top:12px;background:#e4402c10}.q input{width:100%;padding:9px;border-radius:8px;border:1px solid var(--line);background:#101217;color:var(--text);font:inherit;margin:8px 0}
.big{font-size:44px;line-height:1}.hide{display:none}label.chk{display:flex;gap:10px;align-items:center;margin:16px 0}
body.nav :focus{outline:3px solid #fff;outline-offset:3px;box-shadow:0 0 0 6px #e4402c66}
body.nav .opt:focus-within{outline:3px solid #fff;outline-offset:2px}
.yn label{display:inline-block;padding:4px 10px;margin-top:6px;border-radius:7px;border:1px solid transparent}.yn label:has(input:checked){border-color:var(--acc);background:#e4402c22}
body.nav .yn label:has(input:focus){outline:3px solid #fff;outline-offset:1px}
:focus-visible{outline:3px solid #fff;outline-offset:3px}
.hints{position:absolute;bottom:18px;left:18px;right:18px;color:var(--dim);font-size:12px;line-height:1.7}.hints kbd{display:inline-block;min-width:20px;padding:0 5px;border:1px solid var(--line);border-radius:5px;background:#22252e;color:var(--text);text-align:center;font:600 11px/18px system-ui}
.side{position:relative}
.brpath{font:12.5px ui-monospace,Consolas,monospace;color:var(--dim);word-break:break-all;margin-bottom:6px}
.log:has(~ #qbox .brlist){height:90px}.brlist{max-height:380px;overflow:auto;display:flex;flex-direction:column;gap:4px;padding:2px}
.bri{text-align:left;padding:7px 12px}.bri.file{border-color:var(--acc);font-weight:600}.bri.up{color:var(--dim)}
#osk{position:fixed;left:0;right:0;bottom:0;background:#101217;border-top:2px solid var(--acc);padding:14px;display:none;z-index:9}#osk.on{display:block}
#osk .pv{font:16px ui-monospace,Consolas,monospace;padding:8px 12px;margin:0 auto 10px;max-width:760px;background:#1d2028;border:1px solid var(--line);border-radius:8px;min-height:38px;white-space:pre}
#osk .row{display:flex;justify-content:center;gap:6px;margin:6px 0}#osk button{min-width:52px;padding:10px 0;font-size:16px}#osk button.wide{min-width:120px}
#osk button.sel{outline:3px solid #fff;background:var(--acc);border-color:var(--acc)}
@media(max-width:640px){.side{display:none}.main{padding:22px}#osk button{min-width:28px}}
</style></head><body><div class="win">
<div class="side"><div class="brand"><img src="data:image/png;base64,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" width="30" height="30" alt="">EMU<span>ENDO</span></div><div id="steps"></div><div class="hints" id="hints"></div></div>
<div class="main"><div class="body" id="page"></div><div class="foot" id="foot"></div></div></div><div id="osk"></div>
<script>
const TOKEN=new URLSearchParams(location.search).get('t')||'';
/* ---------- languages ---------- */
const I18N={"en":{"br_h":"Find Ryujinx","br_p":"Ryujinx wasn't found automatically, or you chose to pick it yourself. Open folders until you see it, then select it. Looking for:","br_up":"Up one folder","br_places":"Places","br_cancel":"Cancel","br_empty":"No folders or matching files here.","exit":"Exit","lang_h":"Choose your language","lang_p":"You can change it later from the welcome screen.","language":"Language","next":"Next","back":"Back","start":"Start","collect":"Collect","confirm":"Confirm","continue":"Continue","close":"Close","ok":"OK","s_welcome":"Welcome","s_choose":"Choose","s_ready":"Ready","s_installing":"Installing","s_finished":"Finished","s_invite":"Your invite","s_setup":"Setup","welcome_h":"Welcome to Emuendo","welcome_p":"Private online play for the Switch games you own, with friends and family - Mario Kart 8 Deluxe, Super Smash Bros. Ultimate and Splatoon 2.","pending":"You already asked for an invite. Check your email for your code, or check your request:","b_request":"Request an invite","b_code":"Enter invite code","b_check":"Check my request","req_h":"Request an invite","req_p":"Answer Yes to all three questions and your invite code is sent to your email, which stays linked to your invite.","name_l":"Your name","name_ph":"Letters and numbers","email_l":"Your email","yes":"Yes","no":"No","q_ownGame":"Do you affirm you are using a copy of your own purchased game?","q_familyOnly":"Do you confirm you will only use this server for friends and family who want to continue playing their already purchased games, and not for commercial use?","q_banOk":"Do you accept that violating these rules will result in a permanent ban from the server?","e_allyes":"All three must be answered Yes to ask for an invite.","wait_h":"Request sent","wait_p":"Your invite code is on its way to your email.","wait_p2":"You can leave this open - it continues by itself when your code is ready. Or close it, and use Enter invite code when the email arrives.","checking":"Checking...","denied":"Your request was not approved","still":"Still waiting (checked {t}).","code_h":"Enter your invite code","code_p":"It's in the email you received.","code_ph":"Paste your code here","e_code":"That code didn't work.","hi":"Welcome, {name}","hi_p":"This wizard sets up private online play for your Switch games on Ryujinx.","kv_for":"Invitation for","kv_server":"Server","kv_pc":"This computer","kv_games":"Games","untouched":"Your games, saves and keys are not touched, and your current Ryujinx is kept as a backup.","choose_h":"What would you like to do?","a_setup":"Set up / update","d_setup":"Install the Emuendo Ryujinx build and connect it to the server. Pick this the first time.","a_fix":"Check & fix","d_fix":"Something stopped working: re-check everything, repair it, and save a report for the host.","a_name":"Change username","d_name":"The name other players see in every Emuendo game.","a_refresh":"Refresh access","d_refresh":"Use this if you get errors after your internet address changed.","a_remove":"Remove Emuendo","d_remove":"Put your original Ryujinx back and remove everything Emuendo added.","a_bug":"Report a problem","d_bug":"Collect all the logs into one file you can save, and send it to the host.","bug_p":"This collects the setup results, Ryujinx's logs and settings, the helper's log and network checks into one file. Your keys, account tokens and invite code are left out.","bug_q":"What went wrong?","bug_qs":"(a few words help a lot)","bug_send":"Send it to the host when it's ready","ready_h":"Ready: {t}","ready_p":"Close Ryujinx completely before continuing - it rewrites its settings when it exits.","admin_p":"Your computer may ask for permission or your password once (to trust the server certificate and update the hosts file).","closed":"Ryujinx is closed","working":"Working...","log_note":"Technical details below are in English.","done_h":"All set!","attn_h":"Something needs attention","removed":"Emuendo was removed.","go_online":"Start your game from your usual launcher and go online. If the first join to a new lobby fails, just join again.","bug_file":"Bug report:","save_bug":"Save the bug report to this device","sent":"Sent to the host.","report_saved":"Report saved:","send_it":"send it to the host.","b_report":"Report this problem","b_send":"Send to host","b_again":"Run again","closed_tab":"You can close this tab.","h_move":"move","h_select":"select","h_back":"back","h_next":"next","o_type":"type","o_delete":"delete","o_shift":"shift","o_done":"done","k_Shift":"Shift","k_Space":"Space","k_Delete":"Delete","k_Done":"Done","country_l":"Your country","country_pick":"Choose your country"},"es":{"br_h":"Buscar Ryujinx","br_p":"No se encontr\u00f3 Ryujinx autom\u00e1ticamente, o elegiste buscarlo t\u00fa. Abre carpetas hasta verlo y selecci\u00f3nalo. Se busca:","br_up":"Subir una carpeta","br_places":"Lugares","br_cancel":"Cancelar","br_empty":"Aqu\u00ed no hay carpetas ni archivos que coincidan.","exit":"Salir","lang_h":"Elige tu idioma","lang_p":"Puedes cambiarlo m\u00e1s tarde desde la pantalla de bienvenida.","language":"Idioma","next":"Siguiente","back":"Atr\u00e1s","start":"Empezar","collect":"Recopilar","confirm":"Confirmar","continue":"Continuar","close":"Cerrar","ok":"OK","s_welcome":"Bienvenida","s_choose":"Elegir","s_ready":"Listo","s_installing":"Instalando","s_finished":"Terminado","s_invite":"Tu invitaci\u00f3n","s_setup":"Configuraci\u00f3n","welcome_h":"Bienvenido a Emuendo","welcome_p":"Juego en l\u00ednea privado para los juegos de Switch que tienes, con amigos y familia: Mario Kart 8 Deluxe, Super Smash Bros. Ultimate y Splatoon 2.","pending":"Ya pediste una invitaci\u00f3n. Busca tu c\u00f3digo en tu correo o revisa tu solicitud:","b_request":"Pedir una invitaci\u00f3n","b_code":"Introducir c\u00f3digo","b_check":"Ver mi solicitud","req_h":"Pedir una invitaci\u00f3n","req_p":"Responde S\u00ed a las tres preguntas y tu c\u00f3digo de invitaci\u00f3n se enviar\u00e1 a tu correo, que queda vinculado a tu invitaci\u00f3n.","name_l":"Tu nombre","name_ph":"Letras y n\u00fameros","email_l":"Tu correo electr\u00f3nico","yes":"S\u00ed","no":"No","q_ownGame":"\u00bfAfirmas que usas una copia de un juego que compraste t\u00fa?","q_familyOnly":"\u00bfConfirmas que solo usar\u00e1s este servidor con amigos y familia que quieren seguir jugando a juegos que ya compraron, y no con fines comerciales?","q_banOk":"\u00bfAceptas que incumplir estas reglas supondr\u00e1 una expulsi\u00f3n permanente del servidor?","e_allyes":"Hay que responder S\u00ed a las tres para pedir una invitaci\u00f3n.","wait_h":"Solicitud enviada","wait_p":"Tu c\u00f3digo de invitaci\u00f3n va de camino a tu correo.","wait_p2":"Puedes dejar esto abierto: continuar\u00e1 solo cuando tu c\u00f3digo est\u00e9 listo. O ci\u00e9rralo y usa Introducir c\u00f3digo cuando llegue el correo.","checking":"Comprobando...","denied":"Tu solicitud no fue aprobada","still":"Todav\u00eda esperando (comprobado a las {t}).","code_h":"Introduce tu c\u00f3digo de invitaci\u00f3n","code_p":"Est\u00e1 en el correo que recibiste.","code_ph":"Pega tu c\u00f3digo aqu\u00ed","e_code":"Ese c\u00f3digo no ha funcionado.","hi":"Bienvenido, {name}","hi_p":"Este asistente configura el juego en l\u00ednea privado para tus juegos de Switch en Ryujinx.","kv_for":"Invitaci\u00f3n para","kv_server":"Servidor","kv_pc":"Este equipo","kv_games":"Juegos","untouched":"Tus juegos, partidas guardadas y claves no se tocan, y tu Ryujinx actual se guarda como copia de seguridad.","choose_h":"\u00bfQu\u00e9 quieres hacer?","a_setup":"Configurar / actualizar","d_setup":"Instala la versi\u00f3n Emuendo de Ryujinx y la conecta al servidor. Elige esto la primera vez.","a_fix":"Comprobar y reparar","d_fix":"Algo dej\u00f3 de funcionar: lo vuelve a comprobar todo, lo repara y guarda un informe para el anfitri\u00f3n.","a_name":"Cambiar nombre de usuario","d_name":"El nombre que ven los dem\u00e1s jugadores en todos los juegos de Emuendo.","a_refresh":"Renovar acceso","d_refresh":"\u00dasalo si aparecen errores despu\u00e9s de que cambiara tu direcci\u00f3n de internet.","a_remove":"Quitar Emuendo","d_remove":"Vuelve a poner tu Ryujinx original y quita todo lo que a\u00f1adi\u00f3 Emuendo.","a_bug":"Informar de un problema","d_bug":"Re\u00fane todos los registros en un archivo que puedes guardar y enviar al anfitri\u00f3n.","bug_p":"Esto re\u00fane los resultados de la configuraci\u00f3n, los registros y ajustes de Ryujinx, el registro del ayudante y las pruebas de red en un archivo. Tus claves, tokens de cuenta y c\u00f3digo de invitaci\u00f3n quedan fuera.","bug_q":"\u00bfQu\u00e9 sali\u00f3 mal?","bug_qs":"(unas pocas palabras ayudan mucho)","bug_send":"Enviarlo al anfitri\u00f3n cuando est\u00e9 listo","ready_h":"Listo: {t}","ready_p":"Cierra Ryujinx por completo antes de continuar: reescribe sus ajustes al salir.","admin_p":"Puede que tu equipo pida permiso o tu contrase\u00f1a una vez (para confiar en el certificado del servidor y actualizar el archivo hosts).","closed":"Ryujinx est\u00e1 cerrado","working":"Trabajando...","log_note":"Los detalles t\u00e9cnicos de abajo est\u00e1n en ingl\u00e9s.","done_h":"\u00a1Todo listo!","attn_h":"Algo necesita atenci\u00f3n","removed":"Emuendo se ha quitado.","go_online":"Abre tu juego desde tu lanzador de siempre y con\u00e9ctate. Si la primera vez no puedes unirte a una sala nueva, vuelve a intentarlo.","bug_file":"Informe de error:","save_bug":"Guardar el informe en este dispositivo","sent":"Enviado al anfitri\u00f3n.","report_saved":"Informe guardado:","send_it":"env\u00edaselo al anfitri\u00f3n.","b_report":"Informar de este problema","b_send":"Enviar al anfitri\u00f3n","b_again":"Volver a ejecutar","closed_tab":"Ya puedes cerrar esta pesta\u00f1a.","h_move":"mover","h_select":"elegir","h_back":"atr\u00e1s","h_next":"siguiente","o_type":"escribir","o_delete":"borrar","o_shift":"may\u00fas.","o_done":"listo","k_Shift":"May\u00fas","k_Space":"Espacio","k_Delete":"Borrar","k_Done":"Listo","country_l":"Tu pa\u00eds","country_pick":"Elige tu pa\u00eds"},"fr":{"br_h":"Trouver Ryujinx","br_p":"Ryujinx n'a pas \u00e9t\u00e9 trouv\u00e9 automatiquement, ou vous avez choisi de le chercher vous-m\u00eame. Ouvrez les dossiers jusqu'\u00e0 le voir, puis s\u00e9lectionnez-le. Recherche :","br_up":"Dossier parent","br_places":"Emplacements","br_cancel":"Annuler","br_empty":"Aucun dossier ni fichier correspondant ici.","exit":"Quitter","lang_h":"Choisissez votre langue","lang_p":"Vous pourrez la changer plus tard depuis l'\u00e9cran d'accueil.","language":"Langue","next":"Suivant","back":"Retour","start":"D\u00e9marrer","collect":"Rassembler","confirm":"Confirmer","continue":"Continuer","close":"Fermer","ok":"OK","s_welcome":"Accueil","s_choose":"Choix","s_ready":"Pr\u00eat","s_installing":"Installation","s_finished":"Termin\u00e9","s_invite":"Votre invitation","s_setup":"Installation","welcome_h":"Bienvenue sur Emuendo","welcome_p":"Le jeu en ligne priv\u00e9 pour les jeux Switch que vous poss\u00e9dez, entre amis et en famille : Mario Kart 8 Deluxe, Super Smash Bros. Ultimate et Splatoon 2.","pending":"Vous avez d\u00e9j\u00e0 demand\u00e9 une invitation. Cherchez votre code dans vos e-mails, ou consultez votre demande :","b_request":"Demander une invitation","b_code":"Saisir un code","b_check":"Voir ma demande","req_h":"Demander une invitation","req_p":"R\u00e9pondez Oui aux trois questions et votre code d'invitation sera envoy\u00e9 \u00e0 votre adresse e-mail, qui reste li\u00e9e \u00e0 votre invitation.","name_l":"Votre nom","name_ph":"Lettres et chiffres","email_l":"Votre e-mail","yes":"Oui","no":"Non","q_ownGame":"Affirmez-vous utiliser une copie d'un jeu que vous avez achet\u00e9 vous-m\u00eame ?","q_familyOnly":"Confirmez-vous n'utiliser ce serveur qu'avec des amis et de la famille qui veulent continuer \u00e0 jouer \u00e0 des jeux d\u00e9j\u00e0 achet\u00e9s, et pas \u00e0 des fins commerciales ?","q_banOk":"Acceptez-vous que le non-respect de ces r\u00e8gles entra\u00eene un bannissement d\u00e9finitif du serveur ?","e_allyes":"Il faut r\u00e9pondre Oui aux trois questions pour demander une invitation.","wait_h":"Demande envoy\u00e9e","wait_p":"Votre code d'invitation est en route vers votre bo\u00eete e-mail.","wait_p2":"Vous pouvez laisser cette page ouverte : elle continue toute seule quand votre code est pr\u00eat. Ou fermez-la et utilisez Saisir un code quand l'e-mail arrive.","checking":"V\u00e9rification...","denied":"Votre demande n'a pas \u00e9t\u00e9 accept\u00e9e","still":"Toujours en attente (v\u00e9rifi\u00e9 \u00e0 {t}).","code_h":"Saisissez votre code d'invitation","code_p":"Il se trouve dans l'e-mail que vous avez re\u00e7u.","code_ph":"Collez votre code ici","e_code":"Ce code n'a pas fonctionn\u00e9.","hi":"Bienvenue, {name}","hi_p":"Cet assistant configure le jeu en ligne priv\u00e9 pour vos jeux Switch sur Ryujinx.","kv_for":"Invitation pour","kv_server":"Serveur","kv_pc":"Cet ordinateur","kv_games":"Jeux","untouched":"Vos jeux, sauvegardes et cl\u00e9s ne sont pas modifi\u00e9s, et votre Ryujinx actuel est conserv\u00e9 en sauvegarde.","choose_h":"Que voulez-vous faire ?","a_setup":"Installer / mettre \u00e0 jour","d_setup":"Installe la version Emuendo de Ryujinx et la connecte au serveur. Choisissez ceci la premi\u00e8re fois.","a_fix":"V\u00e9rifier et r\u00e9parer","d_fix":"Quelque chose ne marche plus : tout rev\u00e9rifier, r\u00e9parer et enregistrer un rapport pour l'h\u00f4te.","a_name":"Changer de nom d'utilisateur","d_name":"Le nom que voient les autres joueurs dans tous les jeux Emuendo.","a_refresh":"Renouveler l'acc\u00e8s","d_refresh":"\u00c0 utiliser en cas d'erreurs apr\u00e8s un changement de votre adresse internet.","a_remove":"Supprimer Emuendo","d_remove":"Remet votre Ryujinx d'origine et retire tout ce qu'Emuendo a ajout\u00e9.","a_bug":"Signaler un probl\u00e8me","d_bug":"Rassemble tous les journaux dans un fichier que vous pouvez enregistrer et envoyer \u00e0 l'h\u00f4te.","bug_p":"Ceci rassemble les r\u00e9sultats de l'installation, les journaux et r\u00e9glages de Ryujinx, le journal de l'assistant r\u00e9seau et les tests r\u00e9seau dans un seul fichier. Vos cl\u00e9s, jetons de compte et code d'invitation en sont exclus.","bug_q":"Que s'est-il pass\u00e9 ?","bug_qs":"(quelques mots aident beaucoup)","bug_send":"L'envoyer \u00e0 l'h\u00f4te quand il est pr\u00eat","ready_h":"Pr\u00eat : {t}","ready_p":"Fermez compl\u00e8tement Ryujinx avant de continuer : il r\u00e9\u00e9crit ses r\u00e9glages en quittant.","admin_p":"Votre ordinateur peut demander une autorisation ou votre mot de passe une fois (pour faire confiance au certificat du serveur et mettre \u00e0 jour le fichier hosts).","closed":"Ryujinx est ferm\u00e9","working":"En cours...","log_note":"Les d\u00e9tails techniques ci-dessous sont en anglais.","done_h":"Tout est pr\u00eat !","attn_h":"Quelque chose demande votre attention","removed":"Emuendo a \u00e9t\u00e9 supprim\u00e9.","go_online":"Lancez votre jeu depuis votre lanceur habituel et passez en ligne. Si la premi\u00e8re connexion \u00e0 un nouveau salon \u00e9choue, r\u00e9essayez simplement.","bug_file":"Rapport de bug :","save_bug":"Enregistrer le rapport sur cet appareil","sent":"Envoy\u00e9 \u00e0 l'h\u00f4te.","report_saved":"Rapport enregistr\u00e9 :","send_it":"envoyez-le \u00e0 l'h\u00f4te.","b_report":"Signaler ce probl\u00e8me","b_send":"Envoyer \u00e0 l'h\u00f4te","b_again":"Relancer","closed_tab":"Vous pouvez fermer cet onglet.","h_move":"d\u00e9placer","h_select":"choisir","h_back":"retour","h_next":"suivant","o_type":"taper","o_delete":"effacer","o_shift":"maj","o_done":"termin\u00e9","k_Shift":"Maj","k_Space":"Espace","k_Delete":"Effacer","k_Done":"OK","country_l":"Votre pays","country_pick":"Choisissez votre pays"},"de":{"br_h":"Ryujinx suchen","br_p":"Ryujinx wurde nicht automatisch gefunden, oder du wolltest es selbst ausw\u00e4hlen. \u00d6ffne Ordner, bis du es siehst, und w\u00e4hle es aus. Gesucht:","br_up":"Einen Ordner nach oben","br_places":"Orte","br_cancel":"Abbrechen","br_empty":"Hier gibt es keine Ordner oder passenden Dateien.","exit":"Beenden","lang_h":"Sprache w\u00e4hlen","lang_p":"Du kannst sie sp\u00e4ter auf dem Startbildschirm \u00e4ndern.","language":"Sprache","next":"Weiter","back":"Zur\u00fcck","start":"Starten","collect":"Sammeln","confirm":"Best\u00e4tigen","continue":"Weiter","close":"Schlie\u00dfen","ok":"OK","s_welcome":"Willkommen","s_choose":"Auswahl","s_ready":"Bereit","s_installing":"Installation","s_finished":"Fertig","s_invite":"Deine Einladung","s_setup":"Einrichtung","welcome_h":"Willkommen bei Emuendo","welcome_p":"Privates Online-Spielen f\u00fcr die Switch-Spiele, die du besitzt, mit Freunden und Familie \u2013 Mario Kart 8 Deluxe, Super Smash Bros. Ultimate und Splatoon 2.","pending":"Du hast schon eine Einladung angefragt. Schau in deinen E-Mails nach deinem Code oder pr\u00fcfe deine Anfrage:","b_request":"Einladung anfragen","b_code":"Code eingeben","b_check":"Meine Anfrage pr\u00fcfen","req_h":"Einladung anfragen","req_p":"Beantworte alle drei Fragen mit Ja, dann wird dein Einladungscode an deine E-Mail-Adresse geschickt, die fest mit deiner Einladung verkn\u00fcpft bleibt.","name_l":"Dein Name","name_ph":"Buchstaben und Zahlen","email_l":"Deine E-Mail","yes":"Ja","no":"Nein","q_ownGame":"Best\u00e4tigst du, dass du eine Kopie eines selbst gekauften Spiels verwendest?","q_familyOnly":"Best\u00e4tigst du, dass du diesen Server nur mit Freunden und Familie nutzt, die ihre bereits gekauften Spiele weiterspielen m\u00f6chten, und nicht kommerziell?","q_banOk":"Akzeptierst du, dass ein Versto\u00df gegen diese Regeln zu einer dauerhaften Sperre vom Server f\u00fchrt?","e_allyes":"Alle drei Fragen m\u00fcssen mit Ja beantwortet werden, um eine Einladung anzufragen.","wait_h":"Anfrage gesendet","wait_p":"Dein Einladungscode ist unterwegs zu deiner E-Mail.","wait_p2":"Du kannst das hier offen lassen \u2013 es geht von selbst weiter, sobald dein Code bereit ist. Oder schlie\u00dfe es und nutze Code eingeben, wenn die E-Mail da ist.","checking":"Wird gepr\u00fcft...","denied":"Deine Anfrage wurde nicht angenommen","still":"Noch nicht fertig (gepr\u00fcft um {t}).","code_h":"Einladungscode eingeben","code_p":"Er steht in der E-Mail, die du bekommen hast.","code_ph":"Code hier einf\u00fcgen","e_code":"Dieser Code hat nicht funktioniert.","hi":"Willkommen, {name}","hi_p":"Dieser Assistent richtet privates Online-Spielen f\u00fcr deine Switch-Spiele in Ryujinx ein.","kv_for":"Einladung f\u00fcr","kv_server":"Server","kv_pc":"Dieser Computer","kv_games":"Spiele","untouched":"Deine Spiele, Spielst\u00e4nde und Schl\u00fcssel werden nicht anger\u00fchrt, und dein aktuelles Ryujinx wird als Sicherung behalten.","choose_h":"Was m\u00f6chtest du tun?","a_setup":"Einrichten / aktualisieren","d_setup":"Installiert die Emuendo-Version von Ryujinx und verbindet sie mit dem Server. W\u00e4hle das beim ersten Mal.","a_fix":"Pr\u00fcfen & reparieren","d_fix":"Etwas funktioniert nicht mehr: alles erneut pr\u00fcfen, reparieren und einen Bericht f\u00fcr den Host speichern.","a_name":"Benutzernamen \u00e4ndern","d_name":"Der Name, den andere Spieler in allen Emuendo-Spielen sehen.","a_refresh":"Zugang erneuern","d_refresh":"Nutze das, wenn nach einer \u00c4nderung deiner Internetadresse Fehler auftreten.","a_remove":"Emuendo entfernen","d_remove":"Stellt dein urspr\u00fcngliches Ryujinx wieder her und entfernt alles, was Emuendo hinzugef\u00fcgt hat.","a_bug":"Problem melden","d_bug":"Sammelt alle Protokolle in einer Datei, die du speichern und an den Host schicken kannst.","bug_p":"Dies sammelt die Einrichtungsergebnisse, die Protokolle und Einstellungen von Ryujinx, das Protokoll des Netzwerkhelfers und Netzwerktests in einer Datei. Deine Schl\u00fcssel, Konto-Tokens und dein Einladungscode bleiben au\u00dfen vor.","bug_q":"Was ist schiefgelaufen?","bug_qs":"(ein paar Worte helfen sehr)","bug_send":"An den Host senden, wenn es fertig ist","ready_h":"Bereit: {t}","ready_p":"Schlie\u00dfe Ryujinx vollst\u00e4ndig, bevor du fortf\u00e4hrst \u2013 es \u00fcberschreibt beim Beenden seine Einstellungen.","admin_p":"Dein Computer fragt eventuell einmal nach einer Erlaubnis oder deinem Passwort (um dem Serverzertifikat zu vertrauen und die Hosts-Datei zu aktualisieren).","closed":"Ryujinx ist geschlossen","working":"Wird ausgef\u00fchrt...","log_note":"Die technischen Details unten sind auf Englisch.","done_h":"Alles fertig!","attn_h":"Etwas braucht deine Aufmerksamkeit","removed":"Emuendo wurde entfernt.","go_online":"Starte dein Spiel wie gewohnt und geh online. Wenn das erste Beitreten zu einer neuen Lobby fehlschl\u00e4gt, tritt einfach noch einmal bei.","bug_file":"Fehlerbericht:","save_bug":"Fehlerbericht auf diesem Ger\u00e4t speichern","sent":"An den Host gesendet.","report_saved":"Bericht gespeichert:","send_it":"schicke ihn an den Host.","b_report":"Dieses Problem melden","b_send":"An den Host senden","b_again":"Erneut ausf\u00fchren","closed_tab":"Du kannst diesen Tab jetzt schlie\u00dfen.","h_move":"bewegen","h_select":"w\u00e4hlen","h_back":"zur\u00fcck","h_next":"weiter","o_type":"tippen","o_delete":"l\u00f6schen","o_shift":"Umschalt","o_done":"fertig","k_Shift":"Umschalt","k_Space":"Leer","k_Delete":"L\u00f6schen","k_Done":"Fertig","country_l":"Dein Land","country_pick":"W\u00e4hle dein Land"},"it":{"br_h":"Trova Ryujinx","br_p":"Ryujinx non \u00e8 stato trovato automaticamente, oppure hai scelto di cercarlo tu. Apri le cartelle finch\u00e9 non lo vedi, poi selezionalo. Si cerca:","br_up":"Su di una cartella","br_places":"Posizioni","br_cancel":"Annulla","br_empty":"Qui non ci sono cartelle o file corrispondenti.","exit":"Esci","lang_h":"Scegli la tua lingua","lang_p":"Potrai cambiarla pi\u00f9 tardi dalla schermata di benvenuto.","language":"Lingua","next":"Avanti","back":"Indietro","start":"Inizia","collect":"Raccogli","confirm":"Conferma","continue":"Continua","close":"Chiudi","ok":"OK","s_welcome":"Benvenuto","s_choose":"Scelta","s_ready":"Pronto","s_installing":"Installazione","s_finished":"Fatto","s_invite":"Il tuo invito","s_setup":"Configurazione","welcome_h":"Benvenuto su Emuendo","welcome_p":"Gioco online privato per i giochi Switch che possiedi, con amici e famiglia: Mario Kart 8 Deluxe, Super Smash Bros. Ultimate e Splatoon 2.","pending":"Hai gi\u00e0 chiesto un invito. Cerca il codice nella tua email o controlla la tua richiesta:","b_request":"Chiedi un invito","b_code":"Inserisci il codice","b_check":"Controlla la richiesta","req_h":"Chiedi un invito","req_p":"Rispondi S\u00ec a tutte e tre le domande e il tuo codice di invito verr\u00e0 inviato alla tua email, che resta collegata al tuo invito.","name_l":"Il tuo nome","name_ph":"Lettere e numeri","email_l":"La tua email","yes":"S\u00ec","no":"No","q_ownGame":"Confermi di usare una copia di un gioco che hai acquistato tu?","q_familyOnly":"Confermi che userai questo server solo con amici e familiari che vogliono continuare a giocare ai giochi gi\u00e0 acquistati, e non per scopi commerciali?","q_banOk":"Accetti che la violazione di queste regole comporti un ban permanente dal server?","e_allyes":"Bisogna rispondere S\u00ec a tutte e tre per chiedere un invito.","wait_h":"Richiesta inviata","wait_p":"Il tuo codice di invito sta arrivando nella tua email.","wait_p2":"Puoi lasciare aperta questa pagina: continuer\u00e0 da sola quando il codice sar\u00e0 pronto. Oppure chiudila e usa Inserisci il codice quando arriva l'email.","checking":"Controllo...","denied":"La tua richiesta non \u00e8 stata approvata","still":"Ancora in attesa (controllato alle {t}).","code_h":"Inserisci il tuo codice di invito","code_p":"Si trova nell'email che hai ricevuto.","code_ph":"Incolla qui il codice","e_code":"Questo codice non ha funzionato.","hi":"Benvenuto, {name}","hi_p":"Questa procedura configura il gioco online privato per i tuoi giochi Switch su Ryujinx.","kv_for":"Invito per","kv_server":"Server","kv_pc":"Questo computer","kv_games":"Giochi","untouched":"I tuoi giochi, salvataggi e chiavi non vengono toccati, e il tuo Ryujinx attuale viene conservato come backup.","choose_h":"Cosa vuoi fare?","a_setup":"Configura / aggiorna","d_setup":"Installa la versione Emuendo di Ryujinx e la collega al server. Scegli questa la prima volta.","a_fix":"Controlla e ripara","d_fix":"Qualcosa ha smesso di funzionare: ricontrolla tutto, ripara e salva un rapporto per l'host.","a_name":"Cambia nome utente","d_name":"Il nome che vedono gli altri giocatori in tutti i giochi Emuendo.","a_refresh":"Rinnova l'accesso","d_refresh":"Usalo se compaiono errori dopo che il tuo indirizzo internet \u00e8 cambiato.","a_remove":"Rimuovi Emuendo","d_remove":"Rimette il tuo Ryujinx originale e toglie tutto ci\u00f2 che Emuendo ha aggiunto.","a_bug":"Segnala un problema","d_bug":"Raccoglie tutti i log in un file che puoi salvare e inviare all'host.","bug_p":"Raccoglie in un unico file i risultati della configurazione, i log e le impostazioni di Ryujinx, il log dell'helper di rete e i test di rete. Chiavi, token dell'account e codice di invito sono esclusi.","bug_q":"Cosa \u00e8 andato storto?","bug_qs":"(poche parole aiutano molto)","bug_send":"Invialo all'host quando \u00e8 pronto","ready_h":"Pronto: {t}","ready_p":"Chiudi completamente Ryujinx prima di continuare: riscrive le sue impostazioni quando si chiude.","admin_p":"Il computer potrebbe chiedere un'autorizzazione o la tua password una volta (per fidarsi del certificato del server e aggiornare il file hosts).","closed":"Ryujinx \u00e8 chiuso","working":"In corso...","log_note":"I dettagli tecnici qui sotto sono in inglese.","done_h":"Tutto pronto!","attn_h":"Qualcosa richiede attenzione","removed":"Emuendo \u00e8 stato rimosso.","go_online":"Avvia il gioco dal solito launcher e vai online. Se il primo ingresso in una nuova lobby non riesce, riprova.","bug_file":"Segnalazione:","save_bug":"Salva la segnalazione su questo dispositivo","sent":"Inviata all'host.","report_saved":"Rapporto salvato:","send_it":"invialo all'host.","b_report":"Segnala questo problema","b_send":"Invia all'host","b_again":"Esegui di nuovo","closed_tab":"Ora puoi chiudere questa scheda.","h_move":"sposta","h_select":"scegli","h_back":"indietro","h_next":"avanti","o_type":"scrivi","o_delete":"cancella","o_shift":"maiusc","o_done":"fatto","k_Shift":"Maiusc","k_Space":"Spazio","k_Delete":"Canc","k_Done":"Fatto","country_l":"Il tuo paese","country_pick":"Scegli il tuo paese"},"pt":{"br_h":"Encontrar o Ryujinx","br_p":"O Ryujinx n\u00e3o foi encontrado automaticamente, ou escolheu procur\u00e1-lo. Abra pastas at\u00e9 o ver e depois selecione-o. A procurar:","br_up":"Subir uma pasta","br_places":"Locais","br_cancel":"Cancelar","br_empty":"N\u00e3o h\u00e1 pastas nem ficheiros correspondentes aqui.","exit":"Sair","lang_h":"Escolha o seu idioma","lang_p":"Pode mud\u00e1-lo mais tarde no ecr\u00e3 de boas-vindas.","language":"Idioma","next":"Seguinte","back":"Voltar","start":"Come\u00e7ar","collect":"Recolher","confirm":"Confirmar","continue":"Continuar","close":"Fechar","ok":"OK","s_welcome":"Boas-vindas","s_choose":"Escolher","s_ready":"Pronto","s_installing":"A instalar","s_finished":"Conclu\u00eddo","s_invite":"O seu convite","s_setup":"Configura\u00e7\u00e3o","welcome_h":"Bem-vindo ao Emuendo","welcome_p":"Jogo online privado para os jogos Switch que tem, com amigos e fam\u00edlia: Mario Kart 8 Deluxe, Super Smash Bros. Ultimate e Splatoon 2.","pending":"J\u00e1 pediu um convite. Procure o seu c\u00f3digo no email ou veja o seu pedido:","b_request":"Pedir um convite","b_code":"Inserir c\u00f3digo","b_check":"Ver o meu pedido","req_h":"Pedir um convite","req_p":"Responda Sim \u00e0s tr\u00eas perguntas e o seu c\u00f3digo de convite ser\u00e1 enviado para o seu email, que fica ligado ao seu convite.","name_l":"O seu nome","name_ph":"Letras e n\u00fameros","email_l":"O seu email","yes":"Sim","no":"N\u00e3o","q_ownGame":"Afirma que est\u00e1 a usar uma c\u00f3pia de um jogo que comprou?","q_familyOnly":"Confirma que s\u00f3 vai usar este servidor com amigos e fam\u00edlia que querem continuar a jogar jogos que j\u00e1 compraram, e n\u00e3o para fins comerciais?","q_banOk":"Aceita que violar estas regras resulta numa expuls\u00e3o permanente do servidor?","e_allyes":"\u00c9 preciso responder Sim \u00e0s tr\u00eas para pedir um convite.","wait_h":"Pedido enviado","wait_p":"O seu c\u00f3digo de convite est\u00e1 a caminho do seu email.","wait_p2":"Pode deixar isto aberto: continua sozinho quando o c\u00f3digo estiver pronto. Ou feche e use Inserir c\u00f3digo quando chegar o email.","checking":"A verificar...","denied":"O seu pedido n\u00e3o foi aprovado","still":"Ainda \u00e0 espera (verificado \u00e0s {t}).","code_h":"Insira o seu c\u00f3digo de convite","code_p":"Est\u00e1 no email que recebeu.","code_ph":"Cole aqui o seu c\u00f3digo","e_code":"Esse c\u00f3digo n\u00e3o funcionou.","hi":"Bem-vindo, {name}","hi_p":"Este assistente configura o jogo online privado para os seus jogos Switch no Ryujinx.","kv_for":"Convite para","kv_server":"Servidor","kv_pc":"Este computador","kv_games":"Jogos","untouched":"Os seus jogos, grava\u00e7\u00f5es e chaves n\u00e3o s\u00e3o alterados, e o seu Ryujinx atual \u00e9 guardado como c\u00f3pia de seguran\u00e7a.","choose_h":"O que quer fazer?","a_setup":"Configurar / atualizar","d_setup":"Instala a vers\u00e3o Emuendo do Ryujinx e liga-a ao servidor. Escolha isto da primeira vez.","a_fix":"Verificar e reparar","d_fix":"Algo deixou de funcionar: volta a verificar tudo, repara e guarda um relat\u00f3rio para o anfitri\u00e3o.","a_name":"Mudar nome de usu\u00e1rio","d_name":"O nome que os outros jogadores veem em todos os jogos do Emuendo.","a_refresh":"Renovar acesso","d_refresh":"Use isto se aparecerem erros depois de o seu endere\u00e7o de internet mudar.","a_remove":"Remover Emuendo","d_remove":"Rep\u00f5e o seu Ryujinx original e remove tudo o que o Emuendo adicionou.","a_bug":"Comunicar um problema","d_bug":"Junta todos os registos num ficheiro que pode guardar e enviar ao anfitri\u00e3o.","bug_p":"Isto junta num ficheiro os resultados da configura\u00e7\u00e3o, os registos e defini\u00e7\u00f5es do Ryujinx, o registo do assistente de rede e os testes de rede. As suas chaves, tokens da conta e c\u00f3digo de convite ficam de fora.","bug_q":"O que correu mal?","bug_qs":"(algumas palavras ajudam muito)","bug_send":"Enviar ao anfitri\u00e3o quando estiver pronto","ready_h":"Pronto: {t}","ready_p":"Feche completamente o Ryujinx antes de continuar: ele reescreve as defini\u00e7\u00f5es ao sair.","admin_p":"O computador pode pedir autoriza\u00e7\u00e3o ou a sua palavra-passe uma vez (para confiar no certificado do servidor e atualizar o ficheiro hosts).","closed":"O Ryujinx est\u00e1 fechado","working":"A trabalhar...","log_note":"Os detalhes t\u00e9cnicos abaixo est\u00e3o em ingl\u00eas.","done_h":"Tudo pronto!","attn_h":"Algo precisa de aten\u00e7\u00e3o","removed":"O Emuendo foi removido.","go_online":"Abra o jogo no lan\u00e7ador habitual e fique online. Se a primeira entrada numa sala nova falhar, tente outra vez.","bug_file":"Relat\u00f3rio de erro:","save_bug":"Guardar o relat\u00f3rio neste dispositivo","sent":"Enviado ao anfitri\u00e3o.","report_saved":"Relat\u00f3rio guardado:","send_it":"envie-o ao anfitri\u00e3o.","b_report":"Comunicar este problema","b_send":"Enviar ao anfitri\u00e3o","b_again":"Executar de novo","closed_tab":"J\u00e1 pode fechar este separador.","h_move":"mover","h_select":"escolher","h_back":"voltar","h_next":"seguinte","o_type":"escrever","o_delete":"apagar","o_shift":"mai\u00fasc.","o_done":"concluir","k_Shift":"Mai\u00fasc","k_Space":"Espa\u00e7o","k_Delete":"Apagar","k_Done":"OK","country_l":"O seu pa\u00eds","country_pick":"Escolha o seu pa\u00eds"},"ja":{"br_h":"Ryujinx\u3092\u63a2\u3059","br_p":"Ryujinx\u304c\u81ea\u52d5\u3067\u898b\u3064\u304b\u3089\u306a\u304b\u3063\u305f\u304b\u3001\u81ea\u5206\u3067\u9078\u3076\u3053\u3068\u306b\u3057\u307e\u3057\u305f\u3002\u898b\u3064\u304b\u308b\u307e\u3067\u30d5\u30a9\u30eb\u30c0\u30fc\u3092\u958b\u304d\u3001\u9078\u629e\u3057\u3066\u304f\u3060\u3055\u3044\u3002\u63a2\u3057\u3066\u3044\u308b\u3082\u306e\uff1a","br_up":"1\u3064\u4e0a\u306e\u30d5\u30a9\u30eb\u30c0\u30fc","br_places":"\u5834\u6240","br_cancel":"\u30ad\u30e3\u30f3\u30bb\u30eb","br_empty":"\u3053\u3053\u306b\u306f\u30d5\u30a9\u30eb\u30c0\u30fc\u3082\u4e00\u81f4\u3059\u308b\u30d5\u30a1\u30a4\u30eb\u3082\u3042\u308a\u307e\u305b\u3093\u3002","exit":"\u7d42\u4e86","lang_h":"\u8a00\u8a9e\u3092\u9078\u3093\u3067\u304f\u3060\u3055\u3044","lang_p":"\u3042\u3068\u3067\u3088\u3046\u3053\u305d\u753b\u9762\u304b\u3089\u5909\u66f4\u3067\u304d\u307e\u3059\u3002","language":"\u8a00\u8a9e","next":"\u6b21\u3078","back":"\u623b\u308b","start":"\u958b\u59cb","collect":"\u53ce\u96c6","confirm":"\u78ba\u5b9a","continue":"\u7d9a\u3051\u308b","close":"\u9589\u3058\u308b","ok":"OK","s_welcome":"\u3088\u3046\u3053\u305d","s_choose":"\u9078\u629e","s_ready":"\u6e96\u5099","s_installing":"\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u4e2d","s_finished":"\u5b8c\u4e86","s_invite":"\u62db\u5f85","s_setup":"\u30bb\u30c3\u30c8\u30a2\u30c3\u30d7","welcome_h":"Emuendo \u3078\u3088\u3046\u3053\u305d","welcome_p":"\u6301\u3063\u3066\u3044\u308bSwitch\u306e\u30b2\u30fc\u30e0\u3067\u3001\u53cb\u3060\u3061\u3084\u5bb6\u65cf\u3068\u30d7\u30e9\u30a4\u30d9\u30fc\u30c8\u306b\u30aa\u30f3\u30e9\u30a4\u30f3\u30d7\u30ec\u30a4\u3002\u30de\u30ea\u30aa\u30ab\u30fc\u30c88 \u30c7\u30e9\u30c3\u30af\u30b9\u3001\u5927\u4e71\u95d8\u30b9\u30de\u30c3\u30b7\u30e5\u30d6\u30e9\u30b6\u30fc\u30ba SPECIAL\u3001\u30b9\u30d7\u30e9\u30c8\u30a5\u30fc\u30f32\u306b\u5bfe\u5fdc\u3002","pending":"\u3059\u3067\u306b\u62db\u5f85\u3092\u30ea\u30af\u30a8\u30b9\u30c8\u3057\u3066\u3044\u307e\u3059\u3002\u30e1\u30fc\u30eb\u3067\u30b3\u30fc\u30c9\u3092\u78ba\u8a8d\u3059\u308b\u304b\u3001\u30ea\u30af\u30a8\u30b9\u30c8\u306e\u72b6\u6cc1\u3092\u78ba\u8a8d\u3057\u3066\u304f\u3060\u3055\u3044\uff1a","b_request":"\u62db\u5f85\u3092\u30ea\u30af\u30a8\u30b9\u30c8","b_code":"\u62db\u5f85\u30b3\u30fc\u30c9\u3092\u5165\u529b","b_check":"\u30ea\u30af\u30a8\u30b9\u30c8\u3092\u78ba\u8a8d","req_h":"\u62db\u5f85\u3092\u30ea\u30af\u30a8\u30b9\u30c8","req_p":"3\u3064\u306e\u8cea\u554f\u3059\u3079\u3066\u306b\u300c\u306f\u3044\u300d\u3068\u7b54\u3048\u308b\u3068\u3001\u62db\u5f85\u30b3\u30fc\u30c9\u304c\u30e1\u30fc\u30eb\u306b\u5c4a\u304d\u307e\u3059\u3002\u30e1\u30fc\u30eb\u30a2\u30c9\u30ec\u30b9\u306f\u62db\u5f85\u306b\u305a\u3063\u3068\u7d10\u3065\u3051\u3089\u308c\u307e\u3059\u3002","name_l":"\u540d\u524d","name_ph":"\u82f1\u6570\u5b57","email_l":"\u30e1\u30fc\u30eb\u30a2\u30c9\u30ec\u30b9","yes":"\u306f\u3044","no":"\u3044\u3044\u3048","q_ownGame":"\u81ea\u5206\u3067\u8cfc\u5165\u3057\u305f\u30b2\u30fc\u30e0\u306e\u30b3\u30d4\u30fc\u3092\u4f7f\u3063\u3066\u3044\u308b\u3053\u3068\u3092\u8a93\u3044\u307e\u3059\u304b\uff1f","q_familyOnly":"\u3053\u306e\u30b5\u30fc\u30d0\u30fc\u306f\u3001\u8cfc\u5165\u6e08\u307f\u306e\u30b2\u30fc\u30e0\u3092\u904a\u3073\u7d9a\u3051\u305f\u3044\u53cb\u3060\u3061\u3084\u5bb6\u65cf\u3068\u3060\u3051\u4f7f\u3044\u3001\u5546\u7528\u76ee\u7684\u3067\u306f\u4f7f\u308f\u306a\u3044\u3053\u3068\u3092\u7d04\u675f\u3057\u307e\u3059\u304b\uff1f","q_banOk":"\u3053\u308c\u3089\u306e\u30eb\u30fc\u30eb\u306b\u9055\u53cd\u3057\u305f\u5834\u5408\u3001\u30b5\u30fc\u30d0\u30fc\u304b\u3089\u6c38\u4e45\u306b\u8ffd\u653e\u3055\u308c\u308b\u3053\u3068\u306b\u540c\u610f\u3057\u307e\u3059\u304b\uff1f","e_allyes":"\u62db\u5f85\u3092\u30ea\u30af\u30a8\u30b9\u30c8\u3059\u308b\u306b\u306f\u30013\u3064\u3059\u3079\u3066\u306b\u300c\u306f\u3044\u300d\u3068\u7b54\u3048\u308b\u5fc5\u8981\u304c\u3042\u308a\u307e\u3059\u3002","wait_h":"\u30ea\u30af\u30a8\u30b9\u30c8\u3092\u9001\u4fe1\u3057\u307e\u3057\u305f","wait_p":"\u62db\u5f85\u30b3\u30fc\u30c9\u3092\u30e1\u30fc\u30eb\u3067\u304a\u9001\u308a\u3057\u3066\u3044\u307e\u3059\u3002","wait_p2":"\u3053\u306e\u753b\u9762\u306f\u958b\u3044\u305f\u307e\u307e\u3067\u5927\u4e08\u592b\u3067\u3059\u3002\u30b3\u30fc\u30c9\u306e\u6e96\u5099\u304c\u3067\u304d\u308b\u3068\u81ea\u52d5\u3067\u9032\u307f\u307e\u3059\u3002\u9589\u3058\u305f\u5834\u5408\u306f\u3001\u30e1\u30fc\u30eb\u304c\u5c4a\u3044\u305f\u3089\u300c\u62db\u5f85\u30b3\u30fc\u30c9\u3092\u5165\u529b\u300d\u3092\u4f7f\u3063\u3066\u304f\u3060\u3055\u3044\u3002","checking":"\u78ba\u8a8d\u4e2d...","denied":"\u30ea\u30af\u30a8\u30b9\u30c8\u306f\u627f\u8a8d\u3055\u308c\u307e\u305b\u3093\u3067\u3057\u305f","still":"\u307e\u3060\u5f85\u3063\u3066\u3044\u307e\u3059\uff08{t} \u306b\u78ba\u8a8d\uff09\u3002","code_h":"\u62db\u5f85\u30b3\u30fc\u30c9\u3092\u5165\u529b","code_p":"\u5c4a\u3044\u305f\u30e1\u30fc\u30eb\u306b\u66f8\u304b\u308c\u3066\u3044\u307e\u3059\u3002","code_ph":"\u3053\u3053\u306b\u30b3\u30fc\u30c9\u3092\u8cbc\u308a\u4ed8\u3051","e_code":"\u305d\u306e\u30b3\u30fc\u30c9\u306f\u4f7f\u3048\u307e\u305b\u3093\u3067\u3057\u305f\u3002","hi":"\u3088\u3046\u3053\u305d\u3001{name} \u3055\u3093","hi_p":"\u3053\u306e\u30a6\u30a3\u30b6\u30fc\u30c9\u306f\u3001Ryujinx\u3067Switch\u30b2\u30fc\u30e0\u306e\u30d7\u30e9\u30a4\u30d9\u30fc\u30c8\u30aa\u30f3\u30e9\u30a4\u30f3\u30d7\u30ec\u30a4\u3092\u8a2d\u5b9a\u3057\u307e\u3059\u3002","kv_for":"\u62db\u5f85\u5148","kv_server":"\u30b5\u30fc\u30d0\u30fc","kv_pc":"\u3053\u306e\u30b3\u30f3\u30d4\u30e5\u30fc\u30bf\u30fc","kv_games":"\u30b2\u30fc\u30e0","untouched":"\u30b2\u30fc\u30e0\u3001\u30bb\u30fc\u30d6\u30c7\u30fc\u30bf\u3001\u30ad\u30fc\u306b\u306f\u89e6\u308c\u307e\u305b\u3093\u3002\u4eca\u306eRyujinx\u306f\u30d0\u30c3\u30af\u30a2\u30c3\u30d7\u3068\u3057\u3066\u6b8b\u308a\u307e\u3059\u3002","choose_h":"\u4f55\u3092\u3057\u307e\u3059\u304b\uff1f","a_setup":"\u30bb\u30c3\u30c8\u30a2\u30c3\u30d7 / \u66f4\u65b0","d_setup":"Emuendo\u7248Ryujinx\u3092\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb\u3057\u3066\u30b5\u30fc\u30d0\u30fc\u306b\u3064\u306a\u304e\u307e\u3059\u3002\u521d\u3081\u3066\u306e\u5834\u5408\u306f\u3053\u308c\u3092\u9078\u3093\u3067\u304f\u3060\u3055\u3044\u3002","a_fix":"\u30c1\u30a7\u30c3\u30af\u3068\u4fee\u5fa9","d_fix":"\u52d5\u304b\u306a\u304f\u306a\u3063\u305f\u3068\u304d\uff1a\u3059\u3079\u3066\u3092\u518d\u30c1\u30a7\u30c3\u30af\u3057\u3066\u4fee\u5fa9\u3057\u3001\u30db\u30b9\u30c8\u5411\u3051\u306e\u30ec\u30dd\u30fc\u30c8\u3092\u4fdd\u5b58\u3057\u307e\u3059\u3002","a_name":"\u30e6\u30fc\u30b6\u30fc\u540d\u3092\u5909\u66f4","d_name":"\u3059\u3079\u3066\u306e Emuendo \u306e\u30b2\u30fc\u30e0\u3067\u307b\u304b\u306e\u30d7\u30ec\u30a4\u30e4\u30fc\u306b\u8868\u793a\u3055\u308c\u308b\u540d\u524d\u3067\u3059\u3002","a_refresh":"\u30a2\u30af\u30bb\u30b9\u3092\u66f4\u65b0","d_refresh":"\u30a4\u30f3\u30bf\u30fc\u30cd\u30c3\u30c8\u306e\u30a2\u30c9\u30ec\u30b9\u304c\u5909\u308f\u3063\u305f\u5f8c\u306b\u30a8\u30e9\u30fc\u304c\u51fa\u308b\u5834\u5408\u306b\u4f7f\u3044\u307e\u3059\u3002","a_remove":"Emuendo\u3092\u524a\u9664","d_remove":"\u5143\u306eRyujinx\u306b\u623b\u3057\u3001Emuendo\u304c\u8ffd\u52a0\u3057\u305f\u3082\u306e\u3092\u3059\u3079\u3066\u524a\u9664\u3057\u307e\u3059\u3002","a_bug":"\u554f\u984c\u3092\u5831\u544a","d_bug":"\u3059\u3079\u3066\u306e\u30ed\u30b0\u30921\u3064\u306e\u30d5\u30a1\u30a4\u30eb\u306b\u307e\u3068\u3081\u3001\u4fdd\u5b58\u3057\u305f\u308a\u30db\u30b9\u30c8\u306b\u9001\u3063\u305f\u308a\u3067\u304d\u307e\u3059\u3002","bug_p":"\u30bb\u30c3\u30c8\u30a2\u30c3\u30d7\u306e\u7d50\u679c\u3001Ryujinx\u306e\u30ed\u30b0\u3068\u8a2d\u5b9a\u3001\u30cd\u30c3\u30c8\u30ef\u30fc\u30af\u88dc\u52a9\u306e\u30ed\u30b0\u3001\u30cd\u30c3\u30c8\u30ef\u30fc\u30af\u30c1\u30a7\u30c3\u30af\u30921\u3064\u306e\u30d5\u30a1\u30a4\u30eb\u306b\u307e\u3068\u3081\u307e\u3059\u3002\u30ad\u30fc\u3001\u30a2\u30ab\u30a6\u30f3\u30c8\u306e\u30c8\u30fc\u30af\u30f3\u3001\u62db\u5f85\u30b3\u30fc\u30c9\u306f\u542b\u307e\u308c\u307e\u305b\u3093\u3002","bug_q":"\u4f55\u304c\u8d77\u304d\u307e\u3057\u305f\u304b\uff1f","bug_qs":"\uff08\u3072\u3068\u3053\u3068\u3067\u3082\u5927\u3044\u306b\u5f79\u7acb\u3061\u307e\u3059\uff09","bug_send":"\u6e96\u5099\u304c\u3067\u304d\u305f\u3089\u30db\u30b9\u30c8\u306b\u9001\u308b","ready_h":"\u6e96\u5099\u5b8c\u4e86\uff1a{t}","ready_p":"\u7d9a\u3051\u308b\u524d\u306bRyujinx\u3092\u5b8c\u5168\u306b\u7d42\u4e86\u3057\u3066\u304f\u3060\u3055\u3044\u3002\u7d42\u4e86\u6642\u306b\u8a2d\u5b9a\u3092\u66f8\u304d\u63db\u3048\u308b\u305f\u3081\u3067\u3059\u3002","admin_p":"\u30b3\u30f3\u30d4\u30e5\u30fc\u30bf\u30fc\u304c\u4e00\u5ea6\u3060\u3051\u8a31\u53ef\u3084\u30d1\u30b9\u30ef\u30fc\u30c9\u3092\u6c42\u3081\u308b\u3053\u3068\u304c\u3042\u308a\u307e\u3059\uff08\u30b5\u30fc\u30d0\u30fc\u8a3c\u660e\u66f8\u3092\u4fe1\u983c\u3057\u3001hosts\u30d5\u30a1\u30a4\u30eb\u3092\u66f4\u65b0\u3059\u308b\u305f\u3081\uff09\u3002","closed":"Ryujinx\u3092\u7d42\u4e86\u3057\u307e\u3057\u305f","working":"\u51e6\u7406\u4e2d...","log_note":"\u4e0b\u306e\u6280\u8853\u7684\u306a\u8a73\u7d30\u306f\u82f1\u8a9e\u3067\u8868\u793a\u3055\u308c\u307e\u3059\u3002","done_h":"\u6e96\u5099\u5b8c\u4e86\uff01","attn_h":"\u78ba\u8a8d\u304c\u5fc5\u8981\u3067\u3059","removed":"Emuendo\u3092\u524a\u9664\u3057\u307e\u3057\u305f\u3002","go_online":"\u3044\u3064\u3082\u306e\u30e9\u30f3\u30c1\u30e3\u30fc\u304b\u3089\u30b2\u30fc\u30e0\u3092\u8d77\u52d5\u3057\u3066\u30aa\u30f3\u30e9\u30a4\u30f3\u306b\u63a5\u7d9a\u3057\u3066\u304f\u3060\u3055\u3044\u3002\u65b0\u3057\u3044\u30ed\u30d3\u30fc\u3078\u306e\u6700\u521d\u306e\u53c2\u52a0\u306b\u5931\u6557\u3057\u305f\u3089\u3001\u3082\u3046\u4e00\u5ea6\u53c2\u52a0\u3057\u3066\u304f\u3060\u3055\u3044\u3002","bug_file":"\u30d0\u30b0\u30ec\u30dd\u30fc\u30c8\uff1a","save_bug":"\u30d0\u30b0\u30ec\u30dd\u30fc\u30c8\u3092\u3053\u306e\u7aef\u672b\u306b\u4fdd\u5b58","sent":"\u30db\u30b9\u30c8\u306b\u9001\u4fe1\u3057\u307e\u3057\u305f\u3002","report_saved":"\u30ec\u30dd\u30fc\u30c8\u3092\u4fdd\u5b58\u3057\u307e\u3057\u305f\uff1a","send_it":"\u30db\u30b9\u30c8\u306b\u9001\u3063\u3066\u304f\u3060\u3055\u3044\u3002","b_report":"\u3053\u306e\u554f\u984c\u3092\u5831\u544a","b_send":"\u30db\u30b9\u30c8\u306b\u9001\u308b","b_again":"\u3082\u3046\u4e00\u5ea6\u5b9f\u884c","closed_tab":"\u3053\u306e\u30bf\u30d6\u306f\u9589\u3058\u3066\u304b\u307e\u3044\u307e\u305b\u3093\u3002","h_move":"\u79fb\u52d5","h_select":"\u6c7a\u5b9a","h_back":"\u623b\u308b","h_next":"\u6b21\u3078","o_type":"\u5165\u529b","o_delete":"\u524a\u9664","o_shift":"\u5927\u6587\u5b57","o_done":"\u5b8c\u4e86","k_Shift":"\u5927\u6587\u5b57","k_Space":"\u30b9\u30da\u30fc\u30b9","k_Delete":"\u524a\u9664","k_Done":"\u5b8c\u4e86","country_l":"\u56fd\u30fb\u5730\u57df","country_pick":"\u56fd\u30fb\u5730\u57df\u3092\u9078\u3093\u3067\u304f\u3060\u3055\u3044"}};
const LANGS=[["en","English"],["es","Espa\u00f1ol"],["fr","Fran\u00e7ais"],["de","Deutsch"],["it","Italiano"],["pt","Portugu\u00eas"],["ja","\u65e5\u672c\u8a9e"]];let LANG='en';
function T(k,v){let s=(I18N[LANG]||I18N.en)[k];if(s==null)s=I18N.en[k];if(s==null)s=k;if(v)for(const x in v)s=s.split('{'+x+'}').join(v[x]);return s}
function esc(x){return String(x==null?'':x).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
function setLang(l){LANG=I18N[l]?l:'en';document.documentElement.lang=LANG;hints()}
const STEPS=['s_welcome','s_choose','s_ready','s_installing','s_finished'];let cur=0,info={},action='setup',seen=0,polling=false,lastQ=null;
const $=id=>document.getElementById(id);
async function api(p,b){const r=await fetch(p+(p.includes('?')?'&':'?')+'t='+TOKEN,b?{method:'POST',body:JSON.stringify(b)}:{});return r.json()}
function steps(){$('steps').innerHTML=STEPS.map((s,i)=>`<div class="st ${i<cur?'done':i==cur?'on':''}"><b>${i<cur?'&#10003;':i+1}</b>${esc(T(s))}</div>`).join('')}
async function exitApp(){try{await api('/quit',{})}catch(e){}document.body.innerHTML=`<p style="padding:40px">${esc(T('closed_tab'))}</p>`}
function foot(btns){$('foot').innerHTML='';if(cur!=3&&cur!=4){const x=document.createElement('button');x.textContent=T('exit');x.id='bexit';x.style.marginRight='auto';x.onclick=exitApp;$('foot').append(x)}btns.forEach(([t,f,pri,dis])=>{const b=document.createElement('button');b.textContent=t;if(pri)b.className='pri';if(t==T('back'))b.dataset.back=1;b.disabled=!!dis;b.onclick=f;$('foot').append(b)});setTimeout(autoFocus,0)}
/* ---------- keyboard, mouse and controller ----------
   Arrows / D-pad / left stick move between choices and buttons, Enter / A selects, Esc / B goes back,
   Start presses the main button. Text boxes get an on-screen keyboard when used with a controller. */
function focusables(){const all=[...document.querySelectorAll('#page button,#page input,#page textarea,#page a[href],#foot button')].filter(e=>!e.disabled&&e.offsetParent!==null);
/* a Yes/No question is one stop: Up/Down go question to question, Left/Right between Yes and No */
const act=document.activeElement,out=[],seen={};for(const e of all){if(e.type=='radio'&&e.closest('.yn')){if(seen[e.name])continue;seen[e.name]=1;const g=all.filter(x=>x.name==e.name);out.push(g.find(x=>x===act)||g.find(x=>x.checked)||g[0])}else out.push(e)}return out}
function autoFocus(){if(oskOn())return;const a=document.activeElement;if(a&&a!==document.body&&document.contains(a)&&a.offsetParent!==null)return;
const f=focusables();const first=f.find(e=>e.type=='radio'&&e.checked)||f.find(e=>e.matches('#page input,#page textarea'))||f.find(e=>e.classList.contains('pri')&&!e.disabled)||f[0];if(first)first.focus({preventScroll:false})}
function move(d){const f=focusables();if(!f.length)return;let i=f.indexOf(document.activeElement);i=i<0?0:(i+d+f.length)%f.length;f[i].focus();if(f[i].scrollIntoView)f[i].scrollIntoView({block:'nearest'})}
function pickSibling(d){const a=document.activeElement;if(a&&a.classList&&a.classList.contains('cpick')){const l=csorted(),i=l.indexOf(a.dataset.v);cpickSet(a,l[i<0?0:(i+d+l.length)%l.length]);return true}if(!a||a.type!='radio')return false;const g=[...document.querySelectorAll(`#page input[name="${a.name}"]`)];const n=g[(g.indexOf(a)+d+g.length)%g.length];if(a.closest('.yn')){n.focus();return true}n.checked=true;n.focus();n.dispatchEvent(new Event('change',{bubbles:true}));return true}
function primary(){const b=[...$('foot').querySelectorAll('button.pri')].pop();if(b&&!b.disabled){b.click();return true}const p=document.querySelector('#page button.pri');if(p&&!p.disabled){p.click();return true}return false}
function back(){if(CL){cpickClose(true);return true}if(BR&&BR.cur&&BR.cur.path){brLoad(BR.cur.parent||'');return true}const b=$('foot').querySelector('button[data-back]');if(b){b.click();return true}return false}
function activate(){const a=document.activeElement;if(!a||a===document.body){autoFocus();return}
if(a.type=='radio'){if(a.checked&&!a.closest('.yn')&&primary())return;a.checked=true;a.dispatchEvent(new Event('change',{bubbles:true}));a.dispatchEvent(new Event('input',{bubbles:true}));return}
if(a.type=='checkbox'){a.click();return}if(a.tagName=='INPUT'||a.tagName=='TEXTAREA'){if(padUsed)openOsk(a);return}a.click()}
function navOn(){document.body.classList.add('nav')}
document.addEventListener('mousemove',()=>document.body.classList.remove('nav'));
/* A controller can arrive both ways: the browser's gamepad support, and as keys from Batocera's
   controller mapping (Emuendo.sh.keys). The same press from the other way right after is skipped. */
let lastNav={};
function navGate(k,src){const now=performance.now(),l=lastNav[k];if(l&&l.src!=src&&now-l.t<250)return false;lastNav[k]={t:now,src};return true}
const NAV_KEYS={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Enter:'a',Escape:'b',PageDown:'start',Insert:'y'};
document.addEventListener('keydown',e=>{const nk=NAV_KEYS[e.key];if(nk&&!navGate(nk,'key')){e.preventDefault();return}if(oskOn())return oskKey(e);const a=document.activeElement,typing=a&&(a.tagName=='TEXTAREA'||(a.tagName=='INPUT'&&!['radio','checkbox'].includes(a.type)));
if(e.key=='Tab'){navOn();return}
if(e.key=='ArrowDown'||(e.key=='ArrowUp')){if(a&&a.tagName=='TEXTAREA')return;e.preventDefault();navOn();move(e.key=='ArrowDown'?1:-1)}
else if(e.key=='ArrowLeft'||e.key=='ArrowRight'){if(typing)return;e.preventDefault();navOn();if(!pickSibling(e.key=='ArrowRight'?1:-1))move(e.key=='ArrowRight'?1:-1)}
else if(e.key=='Enter'){if(a&&a.tagName=='TEXTAREA'&&!e.ctrlKey&&!padUsed)return;e.preventDefault();if(typing){if(padUsed)openOsk(a);else primary()||move(1)}else activate()}
else if(e.key=='Escape'){e.preventDefault();back()}
else if(e.key=='PageDown'){e.preventDefault();navOn();primary()}});
/* gamepad */
let padUsed=new URLSearchParams(location.search).get('pad')=='1',padPrev={},padHeld={};
function padLoop(){const pads=(navigator.getGamepads?[...navigator.getGamepads()]:[]).filter(Boolean);const now=performance.now();const st={};
for(const p of pads){const b=i=>p.buttons[i]&&(p.buttons[i].pressed||p.buttons[i].value>.5);const ax=i=>p.axes[i]||0;
st.up=st.up||b(12)||ax(1)<-.6;st.down=st.down||b(13)||ax(1)>.6;st.left=st.left||b(14)||ax(0)<-.6;st.right=st.right||b(15)||ax(0)>.6;
st.a=st.a||b(0);st.b=st.b||b(1);st.x=st.x||b(2);st.y=st.y||b(3);st.start=st.start||b(9)}
for(const k of Object.keys(st)){if(st[k]){const first=!padPrev[k],rep=['up','down','left','right'].includes(k)&&padHeld[k]&&now-padHeld[k]>320;
if(first||rep){if(first)padHeld[k]=now;else padHeld[k]=now-200;if(!padUsed){padUsed=true;hints()}navOn();padPress(k)}}else padHeld[k]=0}
padPrev=st;requestAnimationFrame(padLoop)}
function padPress(k){if(!navGate(k,'pad'))return;if(oskOn())return oskPad(k);
if(k=='up')move(-1);else if(k=='down')move(1);else if(k=='left'){if(!pickSibling(-1))move(-1)}else if(k=='right'){if(!pickSibling(1))move(1)}
else if(k=='a')activate();else if(k=='b')back();else if(k=='start')primary()}
window.addEventListener('gamepadconnected',()=>{padUsed=true;hints()});requestAnimationFrame(padLoop);
/* on-screen keyboard (controller) */
const OSK_ROWS=[['1','2','3','4','5','6','7','8','9','0'],['q','w','e','r','t','y','u','i','o','p'],['a','s','d','f','g','h','j','k','l','@'],['z','x','c','v','b','n','m','.','_','-'],['Shift','Space','Delete','Done']];
let osk={el:null,r:1,c:0,shift:false};
function oskOn(){return $('osk').classList.contains('on')}
function openOsk(el){osk.el=el;osk.r=1;osk.c=0;osk.shift=false;$('osk').classList.add('on');drawOsk()}
function closeOsk(){$('osk').classList.remove('on');const el=osk.el;osk.el=null;if(el){el.focus();el.dispatchEvent(new Event('input',{bubbles:true}))}}
function drawOsk(){const v=osk.el?osk.el.value:'';$('osk').innerHTML=`<div class="pv">${v.replace(/&/g,'&amp;').replace(/</g,'&lt;')}<span style="color:var(--acc)">|</span></div>`+OSK_ROWS.map((row,r)=>`<div class="row">${row.map((k,c)=>`<button data-r="${r}" data-c="${c}" class="${k.length>1?'wide ':''}${r==osk.r&&c==osk.c?'sel':''}">${k.length>1?esc(T('k_'+k)):(osk.shift?k.toUpperCase():k)}</button>`).join('')}</div>`).join('')+
`<div class="hints" style="position:static;text-align:center;margin-top:8px"><kbd>A</kbd> ${esc(T('o_type'))} &nbsp; <kbd>X</kbd> ${esc(T('o_delete'))} &nbsp; <kbd>Y</kbd> ${esc(T('o_shift'))} &nbsp; <kbd>B</kbd> / <kbd>Start</kbd> ${esc(T('o_done'))}</div>`;
$('osk').querySelectorAll('button').forEach(b=>b.onclick=()=>{osk.r=+b.dataset.r;osk.c=+b.dataset.c;oskType()})}
function oskType(){const k=OSK_ROWS[osk.r][osk.c],el=osk.el;if(!el)return;
if(k=='Done')return closeOsk();if(k=='Shift'){osk.shift=!osk.shift}else if(k=='Delete'){el.value=el.value.slice(0,-1)}else{el.value+=k=='Space'?' ':(osk.shift?k.toUpperCase():k)}
el.dispatchEvent(new Event('input',{bubbles:true}));drawOsk()}
function oskPad(k){const rows=OSK_ROWS;if(k=='up'||k=='down'){osk.r=(osk.r+(k=='down'?1:-1)+rows.length)%rows.length;osk.c=Math.min(osk.c,rows[osk.r].length-1)}
else if(k=='left'||k=='right'){osk.c=(osk.c+(k=='right'?1:-1)+rows[osk.r].length)%rows[osk.r].length}
else if(k=='a')return oskType();else if(k=='x'){osk.el.value=osk.el.value.slice(0,-1);osk.el.dispatchEvent(new Event('input',{bubbles:true}))}else if(k=='y')osk.shift=!osk.shift;else if(k=='b'||k=='start')return closeOsk();drawOsk()}
function oskKey(e){const map={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Enter:'a',Escape:'b',Backspace:'x',PageDown:'start',Insert:'y'};
if(map[e.key]){e.preventDefault();oskPad(map[e.key])}else if(e.key.length==1&&osk.el){e.preventDefault();osk.el.value+=e.key;osk.el.dispatchEvent(new Event('input',{bubbles:true}));drawOsk()}}
function hints(){const h=k=>esc(T(k));$('hints').innerHTML=padUsed?`<kbd>&#9650;&#9660;</kbd> ${h('h_move')} &nbsp;<kbd>A</kbd> ${h('h_select')}<br><kbd>B</kbd> ${h('h_back')} &nbsp;<kbd>Start</kbd> ${h('h_next')}`:`<kbd>&#8593;&#8595;</kbd> / <kbd>Tab</kbd> ${h('h_move')}<br><kbd>Enter</kbd> ${h('h_select')} &nbsp;<kbd>Esc</kbd> ${h('h_back')}`}
hints();
const ACTIONS=['setup','fix','name','refresh','remove','bug'];
const inp='width:100%;padding:9px;border-radius:8px;border:1px solid var(--line);background:#101217;color:var(--text);font:inherit;margin:4px 0 12px';
let gate=null,answers={},langNext=null;
function langPage(after){langNext=after;const P=$('page');$('steps').innerHTML='';
const guess=(navigator.language||'en').slice(0,2).toLowerCase();const sel=info.lang||(I18N[guess]?guess:'en');setLang(sel);
P.innerHTML=`<h1 id="lh">${esc(T('lang_h'))}</h1><p id="lp">${esc(T('lang_p'))}</p>`+LANGS.map(([k,n])=>`<label class="opt"><input type="radio" name="lang" value="${k}" ${k==LANG?'checked':''}> <b>${esc(n)}</b></label>`).join('');
P.querySelectorAll('input').forEach(i=>i.onchange=()=>{setLang(i.value);$('lh').textContent=T('lang_h');$('lp').textContent=T('lang_p');foot([[T('continue'),saveLang,1]])});
foot([[T('continue'),saveLang,1]])}
async function saveLang(){info.lang=LANG;try{await api('/lang',{lang:LANG})}catch(e){}const f=langNext;langNext=null;(f||page)()}
function langBtn(){return `<button id="blang" style="margin-top:14px">&#127760; ${esc(T('language'))}: ${esc((LANGS.find(l=>l[0]==LANG)||['',''])[1])}</button>`}
function hookLang(){const b=$('blang');if(b)b.onclick=()=>langPage(page)}
function gatePage(){const P=$('page');$('steps').innerHTML=['s_welcome','s_invite','s_setup'].map((s,i)=>`<div class="st ${i==0?'on':''}"><b>${i+1}</b>${esc(T(s))}</div>`).join('');
if(gate=='home'){P.innerHTML=`<h1>${esc(T('welcome_h'))}</h1><p>${esc(T('welcome_p'))}</p>
${info.pending?`<p class="q">${esc(T('pending'))}</p>`:''}
<div style="display:flex;gap:12px;flex-wrap:wrap;margin-top:18px"><button class="pri" id="breq">${esc(T('b_request'))}</button><button id="bcode">${esc(T('b_code'))}</button>${info.pending?`<button id="bchk">${esc(T('b_check'))}</button>`:''}</div>${langBtn()}`;
$('breq').onclick=()=>{gate='request';gatePage()};$('bcode').onclick=()=>{gate='code';gatePage()};if(info.pending)$('bchk').onclick=()=>{gate='waiting';gatePage()};hookLang();foot([])}
if(gate=='request'){P.innerHTML=`<h1>${esc(T('req_h'))}</h1><p>${esc(T('req_p'))}</p>
<b>${esc(T('name_l'))}</b><input id="rname" style="${inp}" maxlength="20" placeholder="${esc(T('name_ph'))}"><b>${esc(T('country_l'))}</b>${cpickHtml('rcountry',info.country||cguess())}<b>${esc(T('email_l'))}</b><input id="remail" style="${inp}" type="email" placeholder="you@example.com">`+
info.questions.map(([k,q])=>`<div class="opt yn" style="cursor:default"><div>${esc(T('q_'+k))}</div><label style="margin-right:18px"><input type="radio" name="${k}" value="yes"> ${esc(T('yes'))}</label><label><input type="radio" name="${k}" value="no"> ${esc(T('no'))}</label></div>`).join('')+`<p id="rerr" style="color:var(--bad)"></p>`;
const check=()=>{answers={};info.questions.forEach(([k])=>{const c=P.querySelector(`input[name=${k}]:checked`);answers[k]=c?c.value=='yes':null});
const allYes=info.questions.every(([k])=>answers[k]===true),anyNo=info.questions.some(([k])=>answers[k]===false);
const okEmail=/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test($('remail').value.trim()),okName=/[A-Za-z0-9]/.test($('rname').value),okCountry=!!$('rcountry').dataset.v;
$('rerr').textContent=anyNo?T('e_allyes'):'';$('foot').lastChild.disabled=!(allYes&&okEmail&&okName&&okCountry)};
foot([[T('back'),()=>{gate='home';gatePage()}],[T('confirm'),async()=>{$('foot').lastChild.disabled=true;const r=await api('/request',{name:$('rname').value,email:$('remail').value.trim(),country:$('rcountry').dataset.v,answers,lang:LANG});
if(r.ok){gate='waiting';info.pending=true;gatePage()}else{$('rerr').textContent=r.error;$('foot').lastChild.disabled=false}},1,1]]);
P.querySelectorAll('input').forEach(i=>{i.oninput=check;i.onchange=check});const rc=$('rcountry');cpickHook(rc);rc.onchange=check}
if(gate=='waiting'){P.innerHTML=`<h1>${esc(T('wait_h'))}</h1><p>${esc(T('wait_p'))}</p>
<p>${esc(T('wait_p2'))}</p><p id="wst" style="color:var(--dim)">${esc(T('checking'))}</p>`;
foot([[T('back'),()=>{gate='home';gatePage()}],[T('b_code'),()=>{gate='code';gatePage()}]]);waitLoop()}
if(gate=='code'){P.innerHTML=`<h1>${esc(T('code_h'))}</h1><p>${esc(T('code_p'))}</p><input id="code" style="${inp}" placeholder="${esc(T('code_ph'))}"><p id="cerr" style="color:var(--bad)"></p>`;
foot([[T('back'),()=>{gate='home';gatePage()}],[T('continue'),async()=>{const r=await api('/code',{code:$('code').value.trim()});if(r.ok){info.player=r.player;info.has_code=true;gate=null;cur=0;page()}else $('cerr').textContent=LANG=='en'?r.error:T('e_code')+' ('+r.error+')'},1]])}}
async function waitLoop(){if(gate!='waiting')return;const r=await api('/reqstatus');if(gate!='waiting')return;
if(r.has_code){info.player=r.player;info.has_code=true;gate=null;cur=0;page();return}
$('wst').textContent=r.status=='denied'?T('denied')+(r.reason?': '+r.reason:'.'):r.status=='pending'?T('still',{t:new Date().toLocaleTimeString()}):(r.reason||T('checking'));
if(r.status!='denied')setTimeout(waitLoop,r.status=='pending'?5000:15000)}
function page(){if(!info.lang)return langPage(page);if(info.general&&!info.has_code){gate=gate||'home';return gatePage()}steps();const P=$('page');
if(cur==0){P.innerHTML=`<h1>${esc(T('hi',{name:info.player}))}</h1><p>${esc(T('hi_p'))}</p>
<div class="kv"><div>${esc(T('kv_for'))}</div><div>${esc(info.player)}</div><div>${esc(T('kv_server'))}</div><div>${esc(info.server)}</div><div>${esc(T('kv_pc'))}</div><div>${esc(info.system_label)}</div><div>${esc(T('kv_games'))}</div><div>Mario Kart 8 Deluxe, Super Smash Bros. Ultimate, Splatoon 2</div></div>
<p>${esc(T('untouched'))}</p>${langBtn()}`;hookLang();foot([[T('next'),()=>{cur=1;page()},1]])}
if(cur==1){P.innerHTML=`<h1>${esc(T('choose_h'))}</h1>`+ACTIONS.map(k=>`<label class="opt"><input type="radio" name="a" value="${k}" ${k==action?'checked':''}> <b>${esc(T('a_'+k))}</b><small>${esc(T('d_'+k))}</small></label>`).join('');
P.querySelectorAll('input').forEach(i=>i.onchange=()=>action=i.value);foot([[T('back'),()=>{cur=0;page()}],[T('next'),()=>{cur=2;page()},1]])}
if(cur==2&&action=='bug'){P.innerHTML=`<h1>${esc(T('a_bug'))}</h1><p>${esc(T('bug_p'))}</p>
<p><b>${esc(T('bug_q'))}</b> ${esc(T('bug_qs'))}</p><textarea id="desc" rows="4" style="width:100%;padding:9px;border-radius:8px;border:1px solid var(--line);background:#101217;color:var(--text);font:inherit"></textarea>
<label class="chk"><input type="checkbox" id="send" checked> ${esc(T('bug_send'))}</label>`;foot([[T('back'),()=>{cur=1;page()}],[T('collect'),()=>start({description:$('desc').value,send:$('send').checked}),1]]);return}
if(cur==2){P.innerHTML=`<h1>${esc(T('ready_h',{t:T('a_'+action)}))}</h1><p>${esc(T('ready_p'))}</p>
${info.needs_admin?`<p>${esc(T('admin_p'))}</p>`:''}
<label class="chk"><input type="checkbox" id="closed"> ${esc(T('closed'))}</label>`;const go=()=>start();foot([[T('back'),()=>{cur=1;page()}],[T('start'),go,1,1]]);
$('closed').onchange=e=>$('foot').lastChild.disabled=!e.target.checked}
if(cur==3){P.innerHTML=`<h1 id="ttl">${esc(T('working'))}</h1><div class="bar"><i id="bar"></i></div>${LANG!='en'?`<p style="margin:0 0 8px;font-size:13px">${esc(T('log_note'))}</p>`:''}<div class="log" id="log"></div><div id="qbox"></div>`;foot([[T('next'),()=>{},1,1]])}
if(cur==4){}}
/* ---------- country picker: a dropdown that a controller can use too ----------
   Left/Right step through the countries, A / Enter / a click opens the list, a letter key jumps to it. */
const COUNTRIES='AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split(' ');let CL=null;
function cname(c){try{return new Intl.DisplayNames([LANG,'en'],{type:'region'}).of(c)||c}catch(e){return c}}
function csorted(){const n={};COUNTRIES.forEach(c=>n[c]=cname(c));return COUNTRIES.slice().sort((a,b)=>n[a].localeCompare(n[b],LANG))}
function cguess(){const m=/[-_]([A-Za-z]{2})\b/.exec(navigator.language||'');const c=m?m[1].toUpperCase():'';return COUNTRIES.includes(c)?c:''}
function cpickHtml(id,v){return `<button type="button" class="cpick" id="${id}" data-v="${esc(v||'')}" style="${inp};text-align:left;display:block">${esc(v?cname(v):T('country_pick'))} &#9662;</button>`}
function cpickSet(b,v){b.dataset.v=v||'';b.innerHTML=esc(v?cname(v):T('country_pick'))+' &#9662;';b.dispatchEvent(new Event('change',{bubbles:true}))}
function cpickHook(b){b.onclick=()=>cpickOpen(b)}
function cpickOpen(b){if(CL)return cpickClose(true);const box=document.createElement('div');box.className='brlist';box.id='clist';box.style.margin='0 0 12px';
csorted().forEach(c=>{const o=document.createElement('button');o.type='button';o.className='bri'+(c==b.dataset.v?' file':'');o.dataset.c=c;o.textContent=cname(c);o.onclick=()=>{cpickSet(b,c);cpickClose(true)};box.append(o)});
b.after(box);CL={b,box};const sel=box.querySelector('.file')||box.firstChild;sel.focus();sel.scrollIntoView({block:'nearest'})}
function cpickClose(refocus){if(!CL)return;const b=CL.b;CL.box.remove();CL=null;if(refocus)b.focus()}
document.addEventListener('keydown',e=>{if(!CL||e.key.length!=1||!/\p{L}/u.test(e.key))return;const k=e.key.toLocaleLowerCase(LANG);const o=[...CL.box.children].find(x=>x.textContent.toLocaleLowerCase(LANG).startsWith(k));if(o){e.preventDefault();o.focus();o.scrollIntoView({block:'nearest'})}},true);
/* ---------- file browser: find a program on this device ---------- */
let BR=null;
function brOpen(q){BR={q};brLoad(null)}
async function brLoad(p){const r=await api('/ls'+(p==null?'':'?path='+encodeURIComponent(p)));if(!BR)return;BR.cur=r;
$('qbox').innerHTML=`<div class="q"><b>${esc(T('br_h'))}</b><p style="margin:4px 0 8px">${esc(T('br_p'))} <code>${esc(BR.q.patterns.join(', '))}</code></p>
<div class="brpath">${esc(r.path||T('br_places'))}</div><div class="brlist" id="brl"></div>
<div style="display:flex;gap:10px;margin-top:10px"><button id="brplaces">&#128205; ${esc(T('br_places'))}</button><button id="brcancel">${esc(T('br_cancel'))}</button></div></div>`;
const L=$('brl'),add=(html,cls,fn)=>{const b=document.createElement('button');b.className='bri '+cls;b.innerHTML=html;b.onclick=fn;L.append(b)};
if(!r.path)r.places.forEach(p=>add('&#128193; '+esc(p),'dir',()=>brLoad(p)));
else{add('&#11014;&#65039; '+esc(T('br_up')),'up',()=>brLoad(r.parent||''));r.files.forEach(f=>add('&#9654; '+esc(f.name),'file',()=>brPick(f.path)));r.dirs.forEach(d=>add('&#128193; '+esc(d.name),'dir',()=>brLoad(d.path)));
if(!r.files.length&&!r.dirs.length)L.insertAdjacentHTML('beforeend',`<p>${esc(T('br_empty'))}</p>`)}
if(r.error)L.insertAdjacentHTML('beforeend',`<p style="color:var(--bad)">${esc(r.error)}</p>`);
$('brplaces').onclick=()=>brLoad('');$('brcancel').onclick=()=>brPick('');
setTimeout(()=>{const f=L.querySelector('.file')||L.querySelector('button');if(f){f.focus();f.scrollIntoView({block:'nearest'})}},0)}
async function brPick(p){if(!BR)return;const id=BR.q.id;BR=null;$('qbox').innerHTML='';await api('/answer',{id,value:p})}
async function start(extra){cur=3;page();await api('/start',Object.assign({action},extra||{}));seen=0;poll()}
function cls(l){return /^\s*OK\b/.test(l)?'ok':/FAIL|Stopped|went wrong/.test(l)?'bad':/^(Step |\[\d)/.test(l)?'hd':''}
async function poll(){const s=await api('/state?since='+seen);const L=$('log');
s.lines.forEach(l=>{const d=document.createElement('div');d.className=cls(l);d.textContent=l;L.append(d)});seen+=s.lines.length;if(s.lines.length)L.scrollTop=L.scrollHeight;
$('bar').style.width=(s.progress*100)+'%';if(s.title&&LANG=='en')$('ttl').textContent=s.title;
if(s.question&&s.question.id!==lastQ&&s.question.type=='browse'){lastQ=s.question.id;brOpen(s.question)}
else if(s.question&&s.question.id!==lastQ&&s.question.type=='country'){lastQ=s.question.id;const q=s.question;$('qbox').innerHTML=`<div class="q"><b>${esc(T('country_l'))}</b>${cpickHtml('qc',q.default||cguess())}<button class="pri" id="send">${esc(T('ok'))}</button></div>`;
const qc=$('qc');cpickHook(qc);qc.focus();$('send').onclick=async()=>{if(!qc.dataset.v){cpickOpen(qc);return}await api('/answer',{id:q.id,value:qc.dataset.v});$('qbox').innerHTML=''}}
else if(s.question&&s.question.id!==lastQ){lastQ=s.question.id;$('qbox').innerHTML=`<div class="q"><b>${esc(s.question.text)}</b><input id="ans" value="${esc(s.question.default||'')}"><button class="pri" id="send">${esc(T('ok'))}</button></div>`;
$('ans').focus();$('ans').onkeydown=e=>{if(e.key=='Enter'&&!padUsed&&!oskOn()){e.preventDefault();e.stopPropagation();$('send').click()}};$('send').onclick=async()=>{await api('/answer',{id:s.question.id,value:$('ans').value});$('qbox').innerHTML=''}}
if(!s.question&&lastQ){lastQ=null;BR=null;$('qbox').innerHTML=''}
if(s.status=='running'){setTimeout(poll,500);return}finish(s)}
function finish(s){cur=4;steps();const good=s.status=='done';const P=$('page');if(s.bug&&action!='bug')action='bug';
P.innerHTML=`<div class="big">${good?'&#9989;':'&#9888;&#65039;'}</div><h1>${esc(good?T('done_h'):T('attn_h'))}</h1>
<p>${good?esc(action=='remove'?T('removed'):T('go_online')):esc(s.error)}</p>
${s.bug?`<p>${esc(T('bug_file'))} <code>${esc(s.bug)}</code></p><p><a href="/download?t=${TOKEN}" style="color:var(--acc);font-weight:600">&#11015; ${esc(T('save_bug'))}</a></p>${s.sent?`<p>&#9989; ${esc(T('sent'))}</p>`:''}`:''}
${s.report&&!s.bug?`<p>${esc(T('report_saved'))} <code>${esc(s.report)}</code>${good?'':' - '+esc(T('send_it'))}</p>`:''}<div class="log" style="height:200px" id="log2"></div>`;
api('/state?since=0').then(a=>{const L=$('log2');a.lines.forEach(l=>{const d=document.createElement('div');d.className=cls(l);d.textContent=l;L.append(d)})});
const fb=[[T('b_again'),()=>{cur=1;page()}]];
if(!good&&!s.bug)fb.push([T('b_report'),()=>{action='bug';cur=2;page()}]);
if(s.bug&&!s.sent)fb.push([T('b_send'),async()=>{cur=3;page();await api('/send',{});seen=0;poll()}]);
foot(fb.concat([[T('close'),async()=>{await api('/quit',{});document.body.innerHTML=`<p style="padding:40px">${esc(T('closed_tab'))}</p>`},1]]))}
api('/info').then(i=>{info=i;if(i.lang)setLang(i.lang);page()});
</script></body></html>"""


class Wizard:
    """Serves the setup wizard page and runs the same steps as the text version behind it."""

    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.status = "idle"
        self.error = ""
        self.question = None
        self.answer = None
        self.answer_ready = threading.Event()
        self.qid = 0
        self.title = ""
        self.progress = 0.0
        self.report = ""
        self.bug_path = ""
        self.bug_sent = False
        self.description = ""
        self.done = threading.Event()
        self.token = base64.urlsafe_b64encode(os.urandom(12)).decode().rstrip("=")

    # hooks the steps call instead of print()/input()
    def on_say(self, line):
        import re
        m = re.match(r"\s*Step (\d+)/(\d+)\s+(.*)", line) or re.match(r"\s*\[(\d+)\]\s+(.*)", line)
        if m and len(m.groups()) == 3:
            self.progress = (int(m.group(1)) - 1) / float(m.group(2))
            self.title = m.group(3)
        elif m:
            self.progress = (int(m.group(1)) - 1) / 6.0
            self.title = m.group(2)

    def on_ask(self, prompt, default=""):
        if "Press Enter" in prompt or prompt.startswith("Choose 1-4"):
            return default  # Ryujinx closed: confirmed on the page; system: this computer
        with self.lock:
            self.qid += 1
            self.question = {"id": self.qid, "text": prompt.strip(), "default": default}
            self.answer_ready.clear()
        self.answer_ready.wait()
        with self.lock:
            ans, self.question = self.answer, None
        return (ans or "").strip().strip('"').strip("'") or default

    def on_country(self, prompt, default=""):
        with self.lock:
            self.qid += 1
            self.question = {"id": self.qid, "type": "country", "text": prompt, "default": default or ""}
            self.answer_ready.clear()
        self.answer_ready.wait()
        with self.lock:
            ans, self.question = (self.answer or "").strip(), None
        return ans

    def on_browse(self, what, patterns, start, dirs_ok):
        with self.lock:
            self.qid += 1
            self.question = {"id": self.qid, "type": "browse", "text": what, "patterns": list(patterns),
                             "start": start or "", "dirs_ok": bool(dirs_ok)}
            self.answer_ready.clear()
        self.answer_ready.wait()
        with self.lock:
            ans, self.question = (self.answer or "").strip(), None
        return ans if ans and os.path.exists(ans) else None

    def run_bug(self, send):
        self.status, self.error = "running", ""
        REPORT.clear()
        try:
            if not self.bug_path or not os.path.isfile(self.bug_path):
                self.title = "Collecting logs"
                self.progress = 0.2
                self.bug_path = collect_bug_report(self.description)
            if send:
                self.title = "Sending to the host"
                self.progress = 0.7
                send_bug_report(self.bug_path, self.description)
                self.bug_sent = True
            self.status = "done"
        except Stop as e:
            bad(str(e))
            self.status, self.error = "failed", str(e)
        except Exception as e:
            bad("Something went wrong: %r" % (e,))
            self.status, self.error = "failed", "Something went wrong: %r" % (e,)
        self.progress = 1.0
        self.title = "Done"

    def run_action(self, action):
        global say_hook, ask_hook
        system = detect_system()
        funcs = {"setup": set_up, "fix": check_and_fix, "name": change_name_only, "refresh": refresh_access, "remove": remove}
        self.status, self.error, self.report = "running", "", ""
        REPORT.clear()
        try:
            funcs.get(action, set_up)()
            self.status = "done"
            if any("FAIL" in l for l in REPORT):
                self.status, self.error = "failed", "Some steps reported a problem (marked FAIL above)."
        except Stop as e:
            bad(str(e))
            self.status, self.error = "failed", str(e)
        except Exception as e:
            bad("Something went wrong: %r" % (e,))
            self.status, self.error = "failed", "Something went wrong: %r" % (e,)
        self.progress = 1.0
        try:  # every run leaves a report next to the invite
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emuendo-report-%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
            with open(path, "w", encoding="utf-8") as f:
                f.write("Emuendo %s for %s on %s (%s)\n" % (action, PLAYER, system, platform.platform()))
                f.write("\n".join(REPORT) + "\n")
            self.report = path
        except OSError:
            pass

    def serve(self, lan=False):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        wiz = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, code, body, ctype="application/json"):
                data = body.encode() if isinstance(body, str) else body
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def allowed(self):
                from urllib.parse import urlparse, parse_qs
                q = parse_qs(urlparse(self.path).query)
                return q.get("t", [""])[0] == wiz.token, q

            def do_GET(self):
                good, q = self.allowed()
                path = self.path.split("?")[0]
                if not good:
                    return self.send(403, "Open the link the setup printed (it has a key in it).", "text/plain")
                if path == "/":
                    return self.send(200, WIZARD_PAGE, "text/html; charset=utf-8")
                if path == "/info":
                    system = detect_system()
                    pending = bool(_store_read().get("request")) if GENERAL_SETUP and not INVITE else False
                    return self.send(200, json.dumps({"player": PLAYER, "server": SERVER_IP, "system": system,
                                                      "system_label": dict(SYSTEMS).get(system, system),
                                                      "needs_admin": system in ("windows", "linux", "macos"),
                                                      "general": GENERAL_SETUP, "has_code": bool(INVITE), "pending": pending,
                                                      "questions": AGREEMENT_QUESTIONS, "lang": _store_read().get("lang", "")}))
                if path == "/ls":
                    with wiz.lock:
                        bq = wiz.question if wiz.question and wiz.question.get("type") == "browse" else None
                    if not bq:
                        return self.send(404, "{}")
                    from urllib.parse import urlparse, parse_qs
                    want = parse_qs(urlparse(self.path).query, keep_blank_values=True).get("path", [None])[0]
                    return self.send(200, json.dumps(list_folder(bq["start"] if want is None else want, bq["patterns"], bq["dirs_ok"])))
                if path == "/reqstatus":
                    try:
                        st, reason = request_status()
                    except Stop as e:
                        st, reason = "error", str(e)
                    return self.send(200, json.dumps({"status": st, "reason": reason, "player": PLAYER, "has_code": bool(INVITE)}))
                if path == "/state":
                    since = int(q.get("since", ["0"])[0] or 0)
                    with wiz.lock:
                        return self.send(200, json.dumps({"lines": REPORT[since:], "status": wiz.status, "error": wiz.error,
                                                          "question": wiz.question, "progress": wiz.progress,
                                                          "title": wiz.title, "report": wiz.report,
                                                          "bug": wiz.bug_path, "sent": wiz.bug_sent}))
                if path == "/download" and wiz.bug_path and os.path.isfile(wiz.bug_path):
                    with open(wiz.bug_path, "rb") as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(wiz.bug_path))
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                return self.send(404, "{}")

            def do_POST(self):
                good, _ = self.allowed()
                if not good:
                    return self.send(403, "{}")
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    body = {}
                path = self.path.split("?")[0]
                if path == "/start" and wiz.status != "running":
                    if body.get("action") == "bug":
                        wiz.description = str(body.get("description", ""))[:2000]
                        wiz.bug_path, wiz.bug_sent = "", False
                        threading.Thread(target=wiz.run_bug, args=(bool(body.get("send")),), daemon=True).start()
                    else:
                        threading.Thread(target=wiz.run_action, args=(body.get("action", "setup"),), daemon=True).start()
                    return self.send(200, '{"ok":true}')
                if path == "/lang":
                    lang = re.sub(r"[^a-z]", "", str(body.get("lang", "")))[:5]
                    try:
                        data = _store_read(); data["lang"] = lang; _store_write(data)
                    except OSError:
                        pass
                    return self.send(200, '{"ok":true}')
                if path == "/request":
                    try:
                        request_invite(str(body.get("name", ""))[:20], str(body.get("email", ""))[:200], body.get("answers") or {},
                                       re.sub(r"[^a-z]", "", str(body.get("lang", "")))[:5], str(body.get("country", ""))[:2])
                        return self.send(200, '{"ok":true}')
                    except Stop as e:
                        return self.send(200, json.dumps({"ok": False, "error": str(e)}))
                if path == "/code":
                    try:
                        name = use_invite_code(str(body.get("code", "")))
                        return self.send(200, json.dumps({"ok": True, "player": name}))
                    except Stop as e:
                        return self.send(200, json.dumps({"ok": False, "error": str(e)}))
                if path == "/send" and wiz.status != "running" and wiz.bug_path:
                    threading.Thread(target=wiz.run_bug, args=(True,), daemon=True).start()
                    return self.send(200, '{"ok":true}')
                if path == "/answer":
                    with wiz.lock:
                        if wiz.question and body.get("id") == wiz.question["id"]:
                            wiz.answer = str(body.get("value", ""))
                            wiz.answer_ready.set()
                    return self.send(200, '{"ok":true}')
                if path == "/quit":
                    wiz.done.set()
                    return self.send(200, '{"ok":true}')
                return self.send(404, "{}")

        srv = ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv


say_hook = None
ask_hook = None


def lan_address():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((SERVER_IP, 443))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "this-box"


def windows_is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run_wizard(lan=False):
    """Opens the setup wizard in the web browser (or prints its address for a phone/PC on Batocera)."""
    global say_hook, ask_hook
    if os.name == "nt" and not windows_is_admin():
        # Like any installer: ask Windows for permission once (needed for the hosts file and the certificate).
        import ctypes
        args = " ".join('"%s"' % a for a in [os.path.abspath(__file__), "--wizard"])
        if ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, args, None, 1) > 32:
            return
        say("Windows didn't give permission; continuing without it (some steps may fail).")
    load_saved_invite()
    wiz = Wizard()
    say_hook, ask_hook = wiz.on_say, wiz.on_ask
    srv = wiz.serve(lan)
    port = srv.server_address[1]
    if lan:
        url = "http://%s:%d/?t=%s" % (lan_address(), port, wiz.token)
        print("\nOpen this address in a web browser on your phone or PC (same home network):\n\n    %s\n" % url)
        print("Leave this window open until the wizard says you're done. Ctrl+C stops it.")
    else:
        url = "http://127.0.0.1:%d/?t=%s" % (port, wiz.token)
        print("The Emuendo setup wizard is opening in your web browser.")
        print("If it doesn't, open: %s" % url)
        import webbrowser
        webbrowser.open(url)
    try:
        while not wiz.done.wait(0.5):
            pass
    except KeyboardInterrupt:
        pass
    srv.shutdown()


def run_kiosk(browser):
    """Batocera Ports (the BUA add-on): the wizard full screen in a browser on the TV, played with a
    controller. Pressing Close in the wizard closes the browser; closing the browser stops the setup."""
    global say_hook, ask_hook
    import subprocess
    load_saved_invite()
    wiz = Wizard()
    say_hook, ask_hook = wiz.on_say, wiz.on_ask
    srv = wiz.serve(False)
    # pad=1: on the TV the controller is the way in, so text fields open the on-screen keyboard
    url = "http://127.0.0.1:%d/?t=%s&pad=1" % (srv.server_address[1], wiz.token)
    profile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser-profile")
    os.makedirs(profile, exist_ok=True)
    cmd = [browser, "--no-sandbox", "--test-type", "--kiosk", "--start-fullscreen", "--no-first-run",
           "--no-default-browser-check", "--disable-translate", "--disable-features=Translate",
           "--user-data-dir=" + profile, "--app=" + url]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        srv.shutdown()
        raise Stop("Could not start the browser (%s): %s" % (browser, e))
    try:
        while not wiz.done.wait(0.5):
            if proc.poll() is not None:
                break
    except KeyboardInterrupt:
        pass
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except Exception:
            proc.kill()
    srv.shutdown()


def main():
    if "--kiosk" in sys.argv:
        i = sys.argv.index("--kiosk")
        browser = sys.argv[i + 1] if len(sys.argv) > i + 1 else os.environ.get("EMUENDO_BROWSER", "")
        return run_kiosk(browser)
    if "--wizard" in sys.argv or ("--text" not in sys.argv and wizard_by_default()):
        return run_wizard(lan=detect_system() == "batocera")
    if "--browser" in sys.argv:
        return run_wizard(lan=True)
    text_main()


def wizard_by_default():
    """The wizard opens by itself on a desktop computer. Over SSH (Batocera, servers) the text
    version runs, with an option to use the wizard from a phone or PC instead."""
    system = detect_system()
    if system == "batocera":
        return False
    if system in ("windows", "macos"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and not os.environ.get("SSH_CONNECTION")


def text_main():
    load_saved_invite()
    if GENERAL_SETUP and not INVITE:
        try:
            if not general_gate_text():
                return
        except Stop as e:
            bad(str(e))
            return
    say("=" * 52)
    say("  Emuendo - private Switch online")
    say("  Invitation for: %s     Server: %s" % (PLAYER, SERVER_IP))
    say("=" * 52)
    say("  1) Set up / update Ryujinx")
    say("  2) Refresh access (if you get errors after your internet address changed)")
    say("  3) Remove Emuendo")
    say("  4) Change your username")
    say("  5) Check & fix (something stopped working)")
    say("  6) Use the setup wizard in a web browser instead (on your phone or PC)")
    say("  7) Report a problem (collect logs into a file and send it to the host)")
    choice = ask("Choose 1-7 [1]: ", "1")
    if choice == "6":
        return run_wizard(lan=True)
    say("")
    try:
        if choice == "2":
            refresh_access()
        elif choice == "3":
            remove()
        elif choice == "4":
            change_name_only()
        elif choice == "5":
            check_and_fix()
        elif choice == "7":
            bug_report()
        else:
            set_up()
    except Stop as e:
        say("")
        bad(str(e))
        say("Stopped at this step.")
    except KeyboardInterrupt:
        say("\nStopped.")
    except Exception as e:  # keep the window readable instead of crashing away
        say("")
        bad("Something went wrong: %r" % (e,))
    if os.name == "nt":
        ask("\nPress Enter to close this window.")


if __name__ == "__main__":
    main()
