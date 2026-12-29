#!/usr/bin/env python3
"""Emuendo on Batocera (BUA add-on): the Switch emulator "Emuendo: NetPlay", next to the Switch
add-on's Eden and Ryujinx, for playing Mario Kart 8 Deluxe, Super Smash Bros. Ultimate and Splatoon 2
online through an Emuendo server.

Emuendo has its own Ryujinx (Ryujinx 1.10.7 from Nextendo, in add-ons/emuendo/ryujinx) and its own
settings (configs/emuendo/Ryujinx). It shares only the saves, installed firmware, updates and DLC with
the Switch add-on's Ryujinx (/userdata/saves/switch/ryujinx/bis, through the Switch add-on's own
switch_config.py, and each game's update and DLC lists) and the keys in /userdata/bios/switch.

Used by:
  configure()         the launchers: the configgen generator (Batocera 43 and earlier) and the
                      batocera-launch emulator (44 and later). Writes Emuendo's Ryujinx settings for
                      the game and gives the command, which runs this file with --play.
  --play <command>    while the game runs: the server's line in /etc/hosts and the local NAT helper
                      (local_nat.py). Both are undone when the game closes.
  --add-emulator      Emuendo in the Switch system's emulators (es_systems_switch.cfg). Run by the
  --remove-emulator   installer, the uninstaller and the boot line (--boot), since reinstalling the
                      Switch add-on replaces that file.
  --migrate           the installer: takes the invite from an earlier Emuendo setup and removes what
                      that setup changed (boot service, Switch add-on patch, its own Ryujinx copy).
  Emuendo-Setup.py    (Ports > Emuendo) the invite, Emuendo's settings and the connection test.

Nothing here downloads or runs code. The server is only asked about the invite (by the setup and the
helper) and carries the game's own network traffic.
"""
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ADDON = "/userdata/system/add-ons/emuendo"
BUILD = f"{ADDON}/ryujinx"
BUILD_EXE = f"{BUILD}/Ryujinx"
BUILD_VERSION = f"{BUILD}/emuendo-build.txt"
CONFIGS = "/userdata/system/configs/emuendo"   # Emuendo's XDG_CONFIG_HOME
HOME = f"{CONFIGS}/Ryujinx"                     # its Ryujinx folder
OVERRIDE = f"{HOME}/nextendo_server_override.json"
WIZARD_FLAG = f"{HOME}/nextendo_setup_done"
INVITE = f"{ADDON}/invite.json"                 # written by Emuendo-Setup.py
HELPER = f"{ADDON}/local_nat.py"
HELPER_CONF = f"{ADDON}/local_nat.json"
CA_BUNDLE = f"{ADDON}/ca-bundle.crt"
LOG = "/userdata/system/logs/emuendo.log"
HELPER_LOG = "/userdata/system/logs/emuendo-helper.log"
SERVER = "emuendo.duckdns.org"

SWITCH = "/userdata/system/add-ons/switch"
STATE = f"{ADDON}/state-ryujinx.json"   # switch_config.py's record of Emuendo's controls (see _switch_config)
KNOWN = f"{ADDON}/controllers.json"     # every controller identity ES handed a game (see _controller_memory)
ES_INPUT = "/userdata/system/configs/emulationstation/es_input.cfg"   # the controllers set up in ES
SLOTS = 8   # how many connected controllers with the same identity Player 1 takes (Ryujinx counts them)
SWITCH_CONFIG = f"{SWITCH}/switch_config.py"
AS_USER = f"{SWITCH}/as-user.py"
RYUJINX_HOME = "/userdata/system/configs/Ryujinx"   # the Switch add-on's Ryujinx
ES_SYSTEMS = "/userdata/system/configs/emulationstation/es_systems_switch.cfg"
BATOCERA_CONF = "/userdata/system/batocera.conf"
ROMS = "/userdata/roms/switch"
ES_NAME, ES_CORE = "Emuendo", "NetPlay"   # shown in ES as "Emuendo: NetPlay"

HOSTS = "/etc/hosts"
HOSTS_MARK = "# emuendo"
HOST_NAMES = "nat.nextendo.network nex.nextendo.network"
NAT_IP = "127.0.0.1"   # NAT check 2 is answered on this machine by the local helper
SYSTEM_CA = "/etc/ssl/certs/ca-certificates.crt"
MAX_MAP_COUNT = "/proc/sys/vm/max_map_count"
MAP_COUNT_NEEDED = 524288   # below it this build stops before the game with a warning
HELPER_WAIT = 10


def log(message):
    line = f"[emuendo] {message}"
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path, data, private=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    if private:
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def build_version():
    try:
        with open(BUILD_VERSION, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def invite():
    return read_json(INVITE) or {}


# --- Emuendo's Ryujinx settings ---------------------------------------------

def _switch_config():
    """The Switch add-on's switch_config.py, pointed at Emuendo's folder: its Ryujinx setup (shared
    saves and keys, controllers, the options chosen in ES) then goes into Emuendo's settings."""
    spec = importlib.util.spec_from_file_location("switch_config", SWITCH_CONFIG)
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    sc.RYUJINX_HOME = HOME
    sc.RYUJINX_JSON = f"{HOME}/Config.json"
    sc.STATE_FILE = f"{ADDON}/state-{{}}.json"
    return sc


def _copy_profiles():
    """Ryujinx's users (system/Profiles.json): on first use, a copy of the Switch add-on Ryujinx's,
    so the same users, with their saves, are there."""
    mine, theirs = f"{HOME}/system/Profiles.json", f"{RYUJINX_HOME}/system/Profiles.json"
    if not os.path.exists(mine) and os.path.isfile(theirs):
        os.makedirs(os.path.dirname(mine), exist_ok=True)
        shutil.copyfile(theirs, mine)


def _apply_username():
    """The player's username (chosen in the setup, kept in invite.json) is the name of the Ryujinx
    user they play as, at every game: the name other players see is the same in every Emuendo game,
    even if the user was renamed in Ryujinx since."""
    name = str((read_json(INVITE) or {}).get("username") or "")
    path = f"{HOME}/system/Profiles.json"
    data = read_json(path) if name else None
    if not data:
        return
    profiles = data.get("profiles") or data.get("Profiles") or []
    last = str(data.get("last_opened") or data.get("LastOpened") or "").lower()
    uid = lambda p: str(p.get("user_id") or p.get("UserId") or "").lower()
    prof = next((p for p in profiles if uid(p) == last), profiles[0] if len(profiles) == 1 else None)
    if prof is None:
        return
    key = "name" if "name" in prof else "Name"
    if prof.get(key) != name:
        prof[key] = name
        write_json(path, data)
        log(f"Ryujinx user named {name} (your username)")


def _share_updates_dlc():
    """Each game's update and DLC lists (games/<id>/updates.json and dlc.json, where Ryujinx and
    content managers record them) are the Switch add-on Ryujinx's: links to its files, so both always
    have the same updates and DLC. The rest of games/<id> (caches, per-game settings) stays separate."""
    top = f"{RYUJINX_HOME}/games"
    try:
        ids = sorted(os.listdir(top))
    except OSError:
        return
    for gid in ids:
        for name in ("updates.json", "dlc.json"):
            theirs, mine = f"{top}/{gid}/{name}", f"{HOME}/games/{gid}/{name}"
            if not os.path.isfile(theirs) or os.path.islink(theirs):
                continue
            if os.path.islink(mine) and os.readlink(mine) == theirs:
                continue
            os.makedirs(os.path.dirname(mine), exist_ok=True)
            if os.path.lexists(mine):
                os.remove(mine)
            os.symlink(theirs, mine)


def _copy_controls():
    """The controls: while Emuendo has no controller set up, the Switch add-on Ryujinx's, so a
    controller set up there (or with the Switch controller option on "emulator") works here too."""
    path = f"{HOME}/Config.json"
    mine, theirs = read_json(path), read_json(f"{RYUJINX_HOME}/Config.json")
    pads = lambda conf: [e for e in (conf or {}).get("input_config") or []
                         if str(e.get("backend", "")).startswith("Gamepad")]
    if mine is not None and not pads(mine) and pads(theirs):
        mine["input_config"] = theirs["input_config"]
        mine["player_input_assignments"] = theirs.get("player_input_assignments", [])
        write_json(path, mine)
        # With them, the Switch add-on's record that it wrote them from ES: with the controller
        # option on "auto", switch_config.py then keeps writing the connected controllers. Without a
        # record (set up by hand in Ryujinx) they stay as they are.
        record = (read_json(f"{SWITCH}/state-ryujinx.json") or {}).get("controls")
        if record is not None:
            state = read_json(STATE) or {}
            state["controls"] = record
            write_json(STATE, state)


def _follow_controllers(sc, controllers, known=()):
    """A saved controller that isn't connected now goes to the controller ES has for that player,
    with its buttons as they are. A controller can come back under another identity: a virtual pad
    (Moonlight, a pad merging service) often takes on the one of the controller behind it, and the
    controller option on "emulator" keeps the saved one. Controllers that are connected stay."""
    path = f"{HOME}/Config.json"
    conf = read_json(path)
    if not conf:
        return
    now, seen = [], {}
    for pad in controllers or []:
        guid = str(getattr(pad, "guid", "") or "").lower()
        index = seen.get(guid, 0)
        seen[guid] = index + 1
        pad_id = sc.ryujinx_pad_id(guid, index)
        if pad_id:
            now.append((pad_id, str(getattr(pad, "real_name", None) or getattr(pad, "name", "") or "Gamepad")))
    connected = {pad_id for pad_id, _ in now}
    moved = {}
    for entry in conf.get("input_config") or []:
        if not str(entry.get("backend", "")).startswith("Gamepad") or entry.get("id") in connected:
            continue
        m = re.match(r"Player(\d+)$", str(entry.get("player_index", "")))
        if not m or not 1 <= int(m.group(1)) <= len(now):
            continue
        pad_id, name = now[int(m.group(1)) - 1]
        moved[entry.get("id")] = pad_id
        log(f"controller for {entry['player_index']}: {entry.get('name')} isn't connected, using {name}")
        entry["id"], entry["name"] = pad_id, name
    assignments = conf.get("player_input_assignments") or []
    for who in assignments:
        for dev in who.get("devices") or []:
            if dev.get("id") in moved:
                dev["id"] = moved[dev["id"]]
    changed = bool(moved)
    # One player: Player 1 takes every controller ES has, and the game follows the one in use (this
    # build's Dynamic Input Swap), so the controller at the box and one over Moonlight both play,
    # whichever slot a pad merging service gave them. With more players set up, each keeps its own.
    pads = [e for e in conf.get("input_config") or [] if str(e.get("backend", "")).startswith("Gamepad")]
    if len(pads) == 1 and pads[0].get("player_index") == "Player1" and now:
        who = next((a for a in assignments if a.get("player_index") == "Player1"), None)
        if who is None:
            who = {"player_index": "Player1", "enable_dynamic_input_swap": False, "devices": []}
            assignments.append(who)
        devices = [d for d in who.get("devices") or [] if d.get("type") != "Controller"]
        # Every identity a controller can come back with during the game, too: a pad merging
        # service's slot takes on the one of the controller behind it, and the game counts that as
        # another controller. Those it knows: set up in ES, or handed to a game before.
        ids = [pads[0]["id"]] + [pad_id for pad_id, _ in now]
        for guid in known:
            ids += [sc.ryujinx_pad_id(guid, i) for i in range(SLOTS)]
        ids = list(dict.fromkeys(i for i in ids if i))
        want = [{"type": "Controller", "id": i, "profile_name": None} for i in ids] + devices
        if who.get("devices") != want or who.get("enable_dynamic_input_swap") is not True:
            who["devices"], who["enable_dynamic_input_swap"] = want, True
            conf["player_input_assignments"] = assignments
            changed = True
            if len(ids) > 1:
                log(f"Player1: any controller, the one in use ({len(known) or len(now)} identities)")
    if changed:
        write_json(path, conf)


NINTENDO = "7e05"   # Nintendo's USB vendor id (057e) as it sits in an SDL GUID


def _swapped_line(pad):
    """ES's SDL mapping of a Nintendo controller with A/B and X/Y swapped (see _nintendo_layout),
    or None for any other controller."""
    guid = str(getattr(pad, "guid", "") or "").lower()
    make = getattr(pad, "generate_sdl_game_db_line", None)
    if len(guid) != 32 or guid[8:12] != NINTENDO or make is None:
        return None
    try:
        fields = make().strip().rstrip(",").split(",")
    except Exception:
        return None
    swap = {"a": "b", "b": "a", "x": "y", "y": "x"}
    out = fields[:2]
    for f in fields[2:]:
        key, sep, value = f.partition(":")
        out.append(swap.get(key, key) + sep + value if sep else f)
    return ",".join(out) + ","


def _es_input_guids():
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(ES_INPUT).getroot()
    except (OSError, ET.ParseError):
        return []
    return [str(c.get("deviceGUID") or "").lower() for c in root.iter("inputConfig")
            if c.get("type") == "joystick" and len(str(c.get("deviceGUID") or "")) == 32]


def _controller_memory(controllers):
    """The controller identities this box has: the ones ES hands the game now first, then the ones
    it handed a game before (kept in controllers.json, with a Nintendo controller's mapping for
    _nintendo_layout), then the ones set up in ES. Returns (identities, Nintendo mappings)."""
    memory = read_json(KNOWN) or {}
    guids, lines = list(memory.get("guids") or []), dict(memory.get("nintendo") or {})
    now = []
    for pad in controllers or []:
        guid = str(getattr(pad, "guid", "") or "").lower()
        if len(guid) != 32:
            continue
        now.append(guid)
        line = _swapped_line(pad)
        if line:
            lines[guid] = line
    remembered = list(dict.fromkeys(now + guids))
    if remembered != guids or lines != (memory.get("nintendo") or {}):
        write_json(KNOWN, {"guids": remembered, "nintendo": lines})
    return list(dict.fromkeys(remembered + _es_input_guids())), lines


def _nintendo_layout(controllers, db="", remembered=None):
    """SDL mappings for Nintendo controllers with A/B and X/Y swapped, for this build.
    This build's controller library reads a Nintendo controller's face buttons the other way round
    from the Switch add-on's Ryujinx (found on a Pro Controller: the layout of an Xbox pad). ES's
    mapping of the controller, with those swapped, puts them back where they are on the controller.
    `db` holds mappings already set (from switch_config.py): theirs for the same controller is
    replaced, the rest kept."""
    lines = {}
    for pad in controllers or []:
        guid = str(getattr(pad, "guid", "") or "").lower()
        line = _swapped_line(pad)
        if line and guid not in lines:
            lines[guid] = line
    # and the Nintendo controllers handed to a game before: one can connect during the game
    for guid, line in (remembered or {}).items():
        lines.setdefault(guid, line)
    if not lines:
        return db
    kept = [l for l in str(db or "").splitlines() if l.strip() and l.split(",")[0].lower() not in lines]
    return "\n".join(kept + list(lines.values()))


def _wanted(internet=True):
    """Online play, and no update check: Ryujinx's own updater would replace this build. The game
    starts full screen straight away: without ignore_applet this build opens its Nextendo home menu
    instead, and without start_no_ui it shows Ryujinx's window around the game."""
    path = f"{HOME}/Config.json"
    conf = read_json(path)
    wanted = {"enable_internet_access": internet, "multiplayer_mode": 0,
              "check_updates_on_start": False, "update_checker_type": "Off",
              "ignore_applet": True, "start_no_ui": True, "start_fullscreen": True,
              "ignore_missing_services": True}
    if conf is None:
        return
    changed = any(conf.get(k) != v for k, v in wanted.items())
    conf.update(wanted)
    # On Wayland this build opens at its saved window size even when started full screen: the size
    # of the screen, from the top left
    size = screen_size()
    window = conf.get("window_startup") if isinstance(conf.get("window_startup"), dict) else {}
    if size:
        want_window = {"window_size_width": size[0], "window_size_height": size[1],
                       "window_position_x": 0, "window_position_y": 0, "window_maximized": True}
        if any(window.get(k) != v for k, v in want_window.items()):
            window.update(want_window)
            conf["window_startup"] = window
            changed = True
    if changed:
        write_json(path, conf)


def screen_size():
    """(width, height) of the screen as Batocera has it, or None."""
    try:
        out = subprocess.run(["batocera-resolution", "currentResolution"], capture_output=True,
                             text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.match(r"^(\d+)x(\d+)$", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _skip_wizard():
    """This build opens a first-start wizard for a Nextendo account (not used here). With the keys in
    place, it has nothing left to do. It also shows its patch notes, and waits before the game, until
    its patch-note marker holds its version."""
    if os.path.isfile(f"{HOME}/system/prod.keys") and not os.path.exists(WIZARD_FLAG):
        with open(WIZARD_FLAG, "w") as f:
            f.write("1")
    version = build_version()
    marker = f"{HOME}/nextendo_patchnote_version"
    if version:
        try:
            with open(marker, encoding="utf-8") as f:
                current = f.read().strip()
        except OSError:
            current = None
        if current != version:
            with open(marker, "w", encoding="utf-8") as f:
                f.write(version)


def prepare():
    """Emuendo's settings without a game (the setup): the shared saves and keys, the users, its
    defaults."""
    sc = _switch_config()
    os.makedirs(HOME, exist_ok=True)
    sc.prepare_ryujinx()
    _copy_profiles()
    if not os.path.exists(sc.RYUJINX_JSON):
        conf = sc.ryujinx_load()   # the Switch add-on's settings template
        if conf is not None:
            sc.ryujinx_defaults(conf)
            sc.ryujinx_save(conf)
    _copy_controls()
    _share_updates_dlc()
    _wanted()
    _skip_wizard()


def write_override(game_ip):
    """Where this build finds the game server. None removes it: the build then plays offline."""
    if game_ip is None:
        if os.path.exists(OVERRIDE):
            os.remove(OVERRIDE)
        return
    write_json(OVERRIDE, {"Enabled": True, "ServerIp": game_ip, "NatIp": NAT_IP})


def configure(config, controllers, rom):
    """For the launchers: Emuendo's settings for the game (or its own window for the rom "config"),
    then (command, env)."""
    sc = _switch_config()
    rom = str(rom or "")
    game = "" if rom == "config" else rom
    os.makedirs(HOME, exist_ok=True)
    _copy_profiles()
    _apply_username()
    if not os.path.exists(sc.RYUJINX_JSON):
        prepare()
    _copy_controls()
    _share_updates_dlc()
    extra = sc.configure_ryujinx(config, controllers, game)
    known, nintendo = _controller_memory(controllers)
    _follow_controllers(sc, controllers, known)
    _wanted()
    _skip_wizard()
    env = dict(sc.env("ryujinx"), **extra)
    db = _nintendo_layout(controllers, env.get("SDL_GAMECONTROLLERCONFIG", ""), nintendo)
    if db:
        env["SDL_GAMECONTROLLERCONFIG"] = db
        if db != extra.get("SDL_GAMECONTROLLERCONFIG"):
            log("Nintendo controller: face buttons as on the controller")
    env.update({"XDG_CONFIG_HOME": CONFIGS, "LANG": "C.UTF-8", "DOTNET_EnableAlternateStackCheck": "1"})
    # Ryujinx refuses to run as root: the Switch add-on's as-user.py runs it as an ordinary user
    command = [sys.executable, f"{ADDON}/emuendo_launch.py", "--play", sys.executable, AS_USER, BUILD_EXE]
    if game:
        command += ["--fullscreen", game]
    log(f"{ES_NAME}: {game or 'its own window'}")
    return command, env


# --- the server ---------------------------------------------------------------

def server_data(inv):
    return inv.get("server_data") or {}


def _ssl_context(ca):
    ctx = ssl.create_default_context()
    if ca:
        ctx.load_verify_locations(cadata=ca)
    return ctx


def _tls_ok(ip, ca, timeout):
    try:
        with socket.create_connection((ip, 443), timeout=timeout) as s:
            with _ssl_context(ca).wrap_socket(s, server_hostname=ip):
                return True
    except (OSError, ssl.SSLError, ValueError):
        return False


def pick_server(inv):
    """(the server for the helper, the address the game uses). On the host's own home network, the
    server's home addresses; everywhere else its public name."""
    sd = server_data(inv)
    home, home_game = sd.get("homeIp"), sd.get("homeGameIp")
    if home and _tls_ok(home, sd.get("ca"), 1.5):
        return home, home_game or home
    name = inv.get("server") or SERVER
    try:
        return name, socket.gethostbyname(name)
    except OSError:
        return name, None


def set_hosts(ip):
    """The server's line in /etc/hosts (this build looks up nat.nextendo.network for NAT check 1).
    None takes it out again."""
    try:
        with open(HOSTS) as f:
            lines = f.read().splitlines()
    except OSError:
        lines = []
    keep = [line for line in lines if HOSTS_MARK not in line]
    if ip:
        keep.append(f"{ip} {HOST_NAMES} {HOSTS_MARK}")
    if keep != lines:
        with open(HOSTS, "w") as f:
            f.write("\n".join(keep) + "\n")


def _ca_bundle(ca):
    """The system's certificates plus the server's, for this build only (SSL_CERT_FILE): the
    system's own list stays as it is."""
    try:
        with open(SYSTEM_CA, encoding="utf-8") as f:
            system = f.read()
    except OSError:
        system = ""
    with open(CA_BUNDLE, "w", encoding="utf-8") as f:
        f.write(system.rstrip("\n") + "\n" + ca.strip() + "\n")
    return CA_BUNDLE


# --- the local NAT helper -------------------------------------------------------

def helper_settings(server, game_ip, code, ca):
    return {"server": server, "relay": game_ip, "token": code, "ca": ca, "log": HELPER_LOG,
            "overrides": [OVERRIDE], "hosts_file": HOSTS}


def helper_answers(seconds):
    end = time.time() + seconds
    while time.time() < end:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(1)
        try:
            s.sendto(struct.pack(">IIII", 1, 0, 0, 0), ("127.0.0.1", 10025))
            if len(s.recvfrom(64)[0]) >= 16:
                return True
        except OSError:
            time.sleep(0.5)
        finally:
            s.close()
    return False


def start_helper(settings, wait=HELPER_WAIT, started=None):
    """Starts local_nat.py (answers Mario Kart's second NAT check on this machine; opens no ports).
    `started` (a list) gets the process as soon as it runs, so it can be stopped while starting."""
    write_json(HELPER_CONF, settings, private=True)
    proc = subprocess.Popen([sys.executable, HELPER], cwd=ADDON, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    if started is not None:
        started.append(proc)
    if helper_answers(wait):
        log("local NAT helper running")
    else:
        log(f"the local NAT helper did not answer (log: {HELPER_LOG})")
    return proc


def run_ipt(*args):
    if not shutil.which("iptables"):
        return False
    return subprocess.run(["iptables", "-w", "-t", "nat", *args], capture_output=True).returncode == 0


def stop_helper(proc):
    """Stops the helper, then clears its firewall rules (EMUENDO chain), also after a crash."""
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    while run_ipt("-D", "OUTPUT", "-j", "EMUENDO"):
        pass
    run_ipt("-F", "EMUENDO")
    run_ipt("-X", "EMUENDO")
    if os.path.exists(HELPER_CONF):
        os.remove(HELPER_CONF)


class _Stopped(Exception):
    pass


_child = []


def _on_signal(signum, _frame):
    """Stopping the launcher (ES ending the game) stops the game, then the cleanup runs. Before the
    game has started there is nothing to wait for."""
    if not _child:
        raise _Stopped()
    if _child[0].poll() is None:
        _child[0].send_signal(signum)


def raise_map_count():
    """Ryujinx needs vm.max_map_count of 524288 or more; Batocera has 65530. Raised while the game
    runs only. Returns the value to put back (None: nothing changed)."""
    try:
        with open(MAX_MAP_COUNT) as f:
            current = int(f.read().strip())
        if current >= MAP_COUNT_NEEDED:
            return None
        with open(MAX_MAP_COUNT, "w") as f:
            f.write(str(MAP_COUNT_NEEDED))
        return current
    except (OSError, ValueError):
        return None


def restore_map_count(value):
    if value is not None:
        try:
            with open(MAX_MAP_COUNT, "w") as f:
                f.write(str(value))
        except OSError:
            pass


def _run(command, env):
    _child.append(subprocess.Popen(command, env=env))
    while True:
        try:
            return _child[0].wait()
        except InterruptedError:
            continue


def play(command):
    _child.clear()
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, _on_signal)
    old_map_count = raise_map_count()
    try:
        return _play(command)
    except _Stopped:
        log("stopped before the game started")
        return 128 + signal.SIGTERM
    finally:
        restore_map_count(old_map_count)


def _play(command):
    env = dict(os.environ)
    inv = invite()
    if not inv.get("code"):
        log("No Emuendo invite on this device yet (Ports > Emuendo): Ryujinx starts without the server")
        write_override(None)
        set_hosts(None)
        return _run(command, env)
    server, ip = pick_server(inv)
    if not ip:
        log(f"Could not look up the server {server}: Ryujinx starts without it")
        write_override(None)
        return _run(command, env)
    ca = server_data(inv).get("ca", "")
    if ca:
        env["SSL_CERT_FILE"] = _ca_bundle(ca)
    helper = []
    try:
        write_override(ip)
        set_hosts(ip)
        log(f"online with the Emuendo server at {ip}")
        start_helper(helper_settings(server, ip, inv["code"], ca), started=helper)
        return _run(command, env)
    finally:
        set_hosts(None)
        stop_helper(helper[0] if helper else None)
        log("game closed: server line and helper removed")


# --- Emuendo in the Switch emulators (es_systems_switch.cfg) ---------------------

def _switch_emulators(root):
    for system in root.findall("system"):
        if (system.findtext("name") or "").strip() == "switch":
            return system.find("emulators")
    return None


def change_emulator(action):
    """Adds or removes Emuendo among the Switch emulators. True when the file changed."""
    if not os.path.isfile(ES_SYSTEMS):
        return False
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    tree = ET.parse(ES_SYSTEMS, parser)
    emulators = _switch_emulators(tree.getroot())
    if emulators is None:
        return False
    ours = [e for e in emulators.findall("emulator") if e.get("name") == ES_NAME]
    if action == "add":
        if ours:
            return False
        emu = ET.SubElement(emulators, "emulator", name=ES_NAME)
        ET.SubElement(ET.SubElement(emu, "cores"), "core", default="false").text = ES_CORE
    else:
        if not ours:
            return False
        for emu in ours:
            emulators.remove(emu)
    ET.indent(tree, "  ")
    tmp = ES_SYSTEMS + ".tmp"
    tree.write(tmp, encoding="UTF-8", xml_declaration=True)
    os.replace(tmp, ES_SYSTEMS)
    return True


def add_emulator():
    return change_emulator("add")


def remove_emulator():
    return change_emulator("remove")


# --- the games that start with Emuendo (batocera.conf) -------------------------

def online_games(titles):
    """[(rom, title)] of the Switch roms whose title ID (in the file name) is one of `titles`."""
    found = []
    try:
        names = sorted(os.listdir(ROMS))
    except OSError:
        return found
    for name in names:
        m = re.search(r"\[(0100[0-9a-fA-F]{12})\]", name)
        if m and m.group(1).lower() in titles and os.path.isfile(os.path.join(ROMS, name)):
            found.append((os.path.join(ROMS, name), titles[m.group(1).lower()]))
    return found


def _conf_lines():
    try:
        with open(BATOCERA_CONF, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return []


def _conf_key(rom, key):
    return 'switch["%s"].%s' % (os.path.basename(rom), key)


def game_emulator(rom):
    prefix = _conf_key(rom, "emulator") + "="
    for line in _conf_lines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return None


def set_game_emulator(rom):
    """The game starts with Emuendo: its own two lines in batocera.conf, nothing else changed."""
    lines = _conf_lines()
    for key, value in (("emulator", ES_NAME), ("core", ES_CORE)):
        prefix = _conf_key(rom, key) + "="
        for i, line in enumerate(lines):
            if line.startswith(prefix):
                lines[i] = prefix + value
                break
        else:
            lines.append(prefix + value)
    tmp = BATOCERA_CONF + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, BATOCERA_CONF)


# --- an earlier Emuendo setup (before the BUA add-on had its own emulator) --------

OLD_DIR = "/userdata/system/emuendo"
OLD_STORE = "/userdata/system/emuendo-invite.json"
OLD_SERVICE = "/userdata/system/services/emuendo_localnat"
OLD_SWITCH_BLOCK = re.compile(r"^[ \t]*# EMUENDO_SBUA_V\d+:.*?^[ \t]*# /EMUENDO_SBUA_V\d+\n", re.M | re.S)
OLD_FEATURES = (
    re.compile(r'[ \t]*<feature name="EMUENDO"[^\n]*value="emuendo"[^\n]*\n(?:[^\n]*\n)*?[ \t]*</feature>\n'),
    re.compile(r'[ \t]*<feature name="INTERNET ACCESS"[^\n]*value="ryujinx_internet_access"[^\n]*'
               r'Added by Emuendo\.">\n(?:[^\n]*\n)*?[ \t]*</feature>\n'),
)


def _edit(path, change):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return False
    new = change(text)
    if new == text:
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    return True


def migrate():
    """Takes the invite from an earlier Emuendo setup, then removes what that setup added: its boot
    service and folder (its own Ryujinx copy, helper and certificate), its EMUENDO option in the
    Switch add-on, its server line and its server settings in the Switch add-on's Ryujinx."""
    if not os.path.exists(INVITE):
        old = read_json(OLD_STORE) or {}
        code = old.get("code") or (read_json(f"{OLD_DIR}/local_nat.json") or {}).get("token")
        if code:
            write_json(INVITE, {"code": code, "name": old.get("name", "")}, private=True)
            print("Kept the invite of the earlier Emuendo setup")
    if os.path.exists(OLD_SERVICE):
        subprocess.run(["bash", OLD_SERVICE, "stop"], capture_output=True)
        if shutil.which("batocera-services"):
            subprocess.run(["batocera-services", "disable", "emuendo_localnat"], capture_output=True)
        os.remove(OLD_SERVICE)
        print("Removed the earlier setup's boot service (emuendo_localnat)")
    stop_helper(None)
    try:
        ca = open(f"{OLD_DIR}/emuendo-ca.crt", encoding="utf-8").read().strip()
    except OSError:
        ca = ""
    if ca and _edit(SYSTEM_CA, lambda t: t.replace("\n" + ca + "\n", "\n").replace(ca, "")):
        print("Took the earlier setup's certificate back out of the system's list")
    if _edit(SWITCH_CONFIG, lambda t: OLD_SWITCH_BLOCK.sub("", t)):
        print("Removed the earlier setup's EMUENDO switch from the Switch add-on")
    features = "/userdata/system/configs/emulationstation/es_features_switch.cfg"

    def drop_features(text):
        for pattern in OLD_FEATURES:
            text = pattern.sub("", text)
        return text

    if _edit(features, drop_features):
        print("Removed the earlier setup's EMUENDO option from the Switch options")
    set_hosts(None)
    for name in ("nextendo_server_override.json", "nextendo_server_override.json.off"):
        if os.path.exists(f"{RYUJINX_HOME}/{name}"):
            os.remove(f"{RYUJINX_HOME}/{name}")
    for path in (OLD_DIR, OLD_STORE):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
            print(f"Removed {path} (the earlier setup's Ryujinx copy and helper)")
        elif os.path.exists(path):
            os.remove(path)


def main():
    args = sys.argv[1:]
    if args[:1] == ["--play"] and len(args) > 1:
        sys.exit(play(args[1:]))
    if args == ["--add-emulator"] or args == ["--boot"]:
        if add_emulator():
            print("Added Emuendo: NetPlay to the Switch emulators")
    elif args == ["--remove-emulator"]:
        if remove_emulator():
            print("Removed Emuendo: NetPlay from the Switch emulators")
    elif args == ["--migrate"]:
        migrate()
    else:
        sys.exit(f"usage: {sys.argv[0]} --play <command> | --add-emulator | --remove-emulator | --boot | --migrate")


if __name__ == "__main__":
    main()
