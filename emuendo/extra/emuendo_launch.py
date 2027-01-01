#!/usr/bin/env python3
"""Emuendo on Batocera (BUA add-on): the Switch emulator "Emuendo: NetPlay", next to the Switch
add-on's Eden and Ryujinx, for playing Mario Kart 8 Deluxe, Super Smash Bros. Ultimate and Splatoon 2
online through an Emuendo server.

Emuendo has its own Ryujinx (Ryujinx 1.10.7 from Nextendo, in add-ons/emuendo/ryujinx) and its own
settings (configs/emuendo/Ryujinx). It shares the saves, installed firmware, updates and DLC with the
Switch add-on's Ryujinx (/userdata/saves/switch/ryujinx/bis, through the Switch add-on's own
switch_config.py, and each game's update and DLC lists) and the keys in /userdata/bios/switch. At every
game it also takes that Ryujinx's users and controls, so a game plays the same in both: same user, same
saves, same controller setup.

Used by:
  configure()         the launchers: the configgen generator (Batocera 43 and earlier) and the
                      batocera-launch emulator (44 and later). Writes Emuendo's Ryujinx settings for
                      the game and gives the command, which runs this file with --play.
  --play <command>    while the game runs: the server's line in /etc/hosts and the local NAT helper
                      (local_nat.py). Both are undone when the game closes. Before the game: the
                      games' BCAT data (stage schedules and the like, see "BCAT" below).
  --add-emulator      Emuendo in the Switch system's emulators (es_systems_switch.cfg). Run by the
  --remove-emulator   installer, the uninstaller and the boot line (--boot), since reinstalling the
                      Switch add-on replaces that file.
  --forget-bcat       the uninstaller: takes out the BCAT data Emuendo put in the saves.
  --migrate           the installer: takes the invite from an earlier Emuendo setup and removes what
                      that setup changed (boot service, Switch add-on patch, its own Ryujinx copy).
  Emuendo-Setup.py    (Ports > Emuendo) the invite, Emuendo's settings and the connection test.

Nothing here downloads or runs code. The server is only asked about the invite (by the setup and the
helper), for the player's account (a player id and token, see ACCOUNT) and the games' BCAT data (files
the games read, never run here), and carries the game's own network traffic.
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
import zipfile
import hashlib
import io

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
KNOWN = f"{ADDON}/controllers.json"     # Nintendo controllers' mappings ES handed a game (see _controller_memory)
SWITCH_CONFIG = f"{SWITCH}/switch_config.py"
AS_USER = f"{SWITCH}/as-user.py"
RYUJINX_HOME = "/userdata/system/configs/Ryujinx"   # the Switch add-on's Ryujinx
ES_SYSTEMS = "/userdata/system/configs/emulationstation/es_systems_switch.cfg"
BATOCERA_CONF = "/userdata/system/batocera.conf"
ROMS = "/userdata/roms/switch"
ES_NAME, ES_CORE = "Emuendo", "NetPlay"   # shown in ES as "Emuendo: NetPlay"

HOSTS = "/etc/hosts"
HOSTS_MARK = "# emuendo"
HOST_NAMES = "nat.nextendo.network nex.nextendo.network nextendo.network"   # the last: its web API
NAT_IP = "127.0.0.1"   # NAT check 2 is answered on this machine by the local helper
SYSTEM_CA = "/etc/ssl/certs/ca-certificates.crt"
MAX_MAP_COUNT = "/proc/sys/vm/max_map_count"
MAP_COUNT_NEEDED = 524288   # below it this build stops before the game with a warning
HELPER_WAIT = 10

# The player's account on the server (pid and token, from /emuendo/account): with it this build counts
# the player as signed in to its network, which it only does when it is pointed at the server the way it
# was pointed at Nextendo (NEXTENDO_SERVER_IP / NEXTENDO_NAT_IP, its web API through /etc/hosts) instead
# of its private-server setting. Then it gives games the account's country (Smash needs it online).
ACCOUNT = f"{ADDON}/account.json"                    # the last account the server gave (for offline starts)
ACCOUNT_NAME = "nextendo_account.txt"
ACCOUNT_STORE = f"{HOME}/nextendo_accounts"          # the build's list of accounts (<pid>.txt)
# Its hosts file (Atmosphere's, in its sdcard; "%" is the network environment, lp1). Signed in, the build
# sends Mario Kart's and Splatoon 2's game servers to NEXTENDO_NAT_IP (Nextendo ran them there); these
# lines put them back where its private-server setting sends them: NAT check 1 and every game server to
# the server, NAT check 2 to the local helper (which answers it with what check 1 saw at the server).
AMS_HOSTS = f"{HOME}/sdcard/atmosphere/hosts/default.txt"
AMS_MARK = "# emuendo"
NAT_CHECK_HOSTS = "nncs2-%.n.n.srv.nintendo.net"
GAME_HOSTS = "nncs1-%.n.n.srv.nintendo.net g2b309e01-%.s.n.srv.nintendo.net g2df33d01-%.p.srv.nintendo.net"

# BCAT: what Nintendo's servers sent each game (Splatoon 2's stage schedule and Salmon Run data, Smash's
# event data). The games need it to go online.
SAVES = "/userdata/saves/switch"
BIS = f"{SAVES}/ryujinx/bis"                                    # the shared saves (see _Switch)
SAVE_INDEX = f"{BIS}/system/save/8000000000000000/0/imkvdb.arc"  # which save folder is which
BCAT_STATE = f"{ADDON}/bcat.json"                               # what Emuendo wrote, and server misses
BCAT_SAVE_TYPE = 2                                               # SaveDataType.Bcat
BCAT_RETRY = 24 * 3600                                           # ask the server again after a miss
# For these titles this build reads a plain folder (<its folder>/bcat-seed/<title>) instead of the
# game's BCAT save
SEED_TITLES = ("0100c2500fc20000", "01008f6008c5e000", "0100a3d008c5c000", "0100f43008c44000",
               "0100d2f00d5c0000", "0100abf008968000", "01008db008c2c000", "01006a800016e000")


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

class _Switch:
    """The Switch add-on's switch_config.py, pointed at Emuendo's folder: its Ryujinx setup (shared
    saves and keys, controllers, the options chosen in ES) then goes into Emuendo's settings. Its
    record of what it wrote goes in Emuendo's folder too (STATE_FILE), never in the Switch add-on's.

    Both versions of switch_config.py are handled: the one with a single Ryujinx (RYUJINX_HOME), and
    the one with an object per emulator (Switch add-on with Eden Nightly, Citron, suyu, Ryujinx
    Canary and Kenji-NX). For the latter, Emuendo is a Ryujinx named "ryujinx" (the same options
    from ES and the same record name as that Ryujinx) with its own folder and that Ryujinx's saves."""

    def __init__(self):
        spec = importlib.util.spec_from_file_location("switch_config", SWITCH_CONFIG)
        sc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sc)
        sc.STATE_FILE = f"{ADDON}/state-{{}}.json"
        self.sc = sc
        self.emu = None
        if hasattr(sc, "Ryujinx") and not hasattr(sc, "RYUJINX_HOME"):
            emu = sc.Ryujinx("ryujinx", os.path.relpath(HOME, sc.CONFIGS), getattr(sc, "RYUJINX_OPTIONS", {}))
            emu.bis = f"{sc.SAVES}/ryujinx/bis"   # the Switch add-on Ryujinx's saves, firmware and installed content
            self.emu = emu
        else:
            sc.RYUJINX_HOME = HOME
            sc.RYUJINX_JSON = f"{HOME}/Config.json"
        self.json = f"{HOME}/Config.json"

    def _call(self, name, *args):
        fn = getattr(self.sc, name)
        return fn(self.emu, *args) if self.emu is not None else fn(*args)

    def prepare_ryujinx(self):
        return self._call("prepare_ryujinx")

    def ryujinx_load(self):
        return self._call("ryujinx_load")

    def ryujinx_defaults(self, conf, game=None):
        if self.emu is not None:
            return self.sc.ryujinx_defaults(conf, game)
        return self.sc.ryujinx_defaults(conf)

    def ryujinx_save(self, conf):
        return self._call("ryujinx_save", conf)

    def configure_ryujinx(self, config, controllers, game):
        return self._call("configure_ryujinx", config, controllers, game)

    def env(self):
        return self.sc.env(self.emu if self.emu is not None else "ryujinx")

    def players(self, controllers):
        return self.sc.players(controllers)

    def ryujinx_pad_id(self, guid, index):
        return self.sc.ryujinx_pad_id(guid, index)


def _switch_config():
    return _Switch()


def _copy_profiles():
    """Ryujinx's users (system/Profiles.json): the Switch add-on Ryujinx's, at every game. A save
    belongs to a user, so both play as the same users with the same saves, also after a user was added
    or picked there. Only the player's username is Emuendo's own (_apply_username, after this)."""
    mine, theirs = f"{HOME}/system/Profiles.json", f"{RYUJINX_HOME}/system/Profiles.json"
    data = read_json(theirs)
    if data is None:
        return
    if read_json(mine) != data:
        write_json(mine, data)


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
    """The controls: the Switch add-on Ryujinx's, at every game, so Emuendo and that Ryujinx always
    have the same controller setup (set it up there, F1 > Applications > Ryujinx, or with the Switch
    controller option). With them, the Switch add-on's record of controls it wrote from ES: the
    controller option then decides for Emuendo exactly as it does for that Ryujinx."""
    path = f"{HOME}/Config.json"
    mine, theirs = read_json(path), read_json(f"{RYUJINX_HOME}/Config.json")
    if mine is None or theirs is None or "input_config" not in theirs:
        return
    want = {"input_config": theirs.get("input_config") or [],
            "player_input_assignments": theirs.get("player_input_assignments") or []}
    if any(mine.get(k) != v for k, v in want.items()):
        mine.update(want)
        write_json(path, mine)
    record = (read_json(f"{SWITCH}/state-ryujinx.json") or {}).get("controls")
    state = read_json(STATE) or {}
    if state.get("controls") != record:
        if record is None:
            state.pop("controls", None)
        else:
            state["controls"] = record
        write_json(STATE, state)


def _follow_controllers(sc, controllers):
    """A saved controller that isn't connected now goes to the controller ES has for that player,
    with its buttons as they are (for this game only: the controls are taken again from the Switch
    add-on's Ryujinx at the next game). A controller can come back under another identity: a virtual
    pad (Moonlight, a pad merging service) often takes on the one of the controller behind it.
    Controllers that are connected stay as they are."""
    path = f"{HOME}/Config.json"
    conf = read_json(path)
    if not conf:
        return
    now, seen = [], {}
    for pad in sc.players(controllers):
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
    for who in conf.get("player_input_assignments") or []:
        for dev in who.get("devices") or []:
            if dev.get("id") in moved:
                dev["id"] = moved[dev["id"]]
    if moved:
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


def _controller_memory(controllers):
    """The mappings of the Nintendo controllers ES handed a game, now and before (kept in
    controllers.json), for _nintendo_layout: one can connect during the game."""
    memory = read_json(KNOWN) or {}
    lines = dict(memory.get("nintendo") or {})
    for pad in controllers or []:
        guid = str(getattr(pad, "guid", "") or "").lower()
        line = _swapped_line(pad)
        if line:
            lines[guid] = line
    if lines != (memory.get("nintendo") or {}) or set(memory) - {"nintendo"}:
        write_json(KNOWN, {"nintendo": lines})
    return lines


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
    if not os.path.exists(sc.json):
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
    if not os.path.exists(sc.json):
        prepare()
    _copy_controls()
    _share_updates_dlc()
    extra = sc.configure_ryujinx(config, controllers, game)
    nintendo = _controller_memory(controllers)
    _follow_controllers(sc, controllers)
    _wanted()
    _skip_wizard()
    env = dict(sc.env(), **extra)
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


# --- the account (see ACCOUNT) -------------------------------------------------

def fetch_account(server, inv, ca, timeout=6):
    """The player's account from the server, or None (a server from before accounts, or not reachable:
    then the last one it gave, if any)."""
    saved = read_json(ACCOUNT) or {}
    try:
        import urllib.request
        req = urllib.request.Request(f"https://{server}/emuendo/account",
                                     headers={"X-Emuendo-Invite": inv["code"], "User-Agent": "emuendo-launcher"})
        with urllib.request.urlopen(req, context=_ssl_context(ca), timeout=timeout) as r:
            data = json.loads(r.read().decode())
    except Exception as e:   # old server (404), offline, certificate: the saved one
        code = getattr(e, "code", None)
        if code in (403, 404):
            if code == 404:
                log("the server has no accounts yet (update it): online with its private-server setting")
            if os.path.exists(ACCOUNT):
                os.remove(ACCOUNT)
            return None
        if saved.get("pid"):
            log(f"could not ask the server for the account ({e}): using the saved one")
        return saved if saved.get("pid") else None
    if not data.get("ok") or not str(data.get("pid", "")).isdigit() or not re.fullmatch(r"[0-9a-f]{16,128}", str(data.get("token", ""))):
        return None
    acct = {"pid": int(data["pid"]), "token": data["token"], "username": str(data.get("username") or ""),
            "country": str(data.get("country") or "")}
    if acct != saved:
        write_json(ACCOUNT, acct, private=True)
    return acct


def _profile_user_id():
    """The Ryujinx user the player plays as (system/Profiles.json, last opened)."""
    data = read_json(f"{HOME}/system/Profiles.json") or {}
    last = str(data.get("last_opened") or data.get("LastOpened") or "")
    if last:
        return last
    profiles = data.get("profiles") or data.get("Profiles") or []
    return str(profiles[0].get("user_id") or profiles[0].get("UserId") or "") if len(profiles) == 1 else ""


def account_file():
    """Where this build keeps the signed-in account: system/nextendo/ once it organized its files
    (text-layout-v1.json), else its folder itself."""
    organized = f"{HOME}/system/nextendo"
    return f"{organized}/{ACCOUNT_NAME}" if os.path.exists(f"{organized}/text-layout-v1.json") else f"{HOME}/{ACCOUNT_NAME}"


def _write_private(path, text):
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return True


def write_account(acct):
    """The account as this build writes it when a player signs in (plain text on Linux)."""
    name = re.sub(r"[\r\n=]", "", acct.get("username") or (read_json(INVITE) or {}).get("username") or "")
    text = (f"pid={acct['pid']}\nusername={name}\nfriend_code=\nnex_token={acct['token']}\n"
            f"profile_user_id={_profile_user_id()}\nmii_data=\nis_guest=0\n")
    changed = _write_private(account_file(), text)
    changed = _write_private(f"{ACCOUNT_STORE}/{acct['pid']}.txt", text) or changed
    # an account the server gave before for the same Ryujinx user (a new invite code): this build would
    # pick the first one for that user, so the old one goes
    me = _profile_user_id().lower()
    try:
        for f in os.listdir(ACCOUNT_STORE):
            path = f"{ACCOUNT_STORE}/{f}"
            if not (f.endswith(".txt") and f[:-4].isdigit()) or f == f"{acct['pid']}.txt" or os.path.getsize(path) > 4096:
                continue
            with open(path, encoding="utf-8") as g:
                fields = dict(line.split("=", 1) for line in g.read().splitlines() if "=" in line)
            if me and fields.get("profile_user_id", "").lower() == me:
                os.remove(path)
    except (OSError, ValueError):
        pass
    if changed:
        log(f"signed in to the server as {name or acct['pid']}"
            + (f" (country {acct['country']})" if acct.get("country") else " (no country chosen yet: Ports > Emuendo)"))


def set_ams_hosts(ip):
    """Emuendo's lines in the build's hosts file (see AMS_HOSTS); None takes them out. Other lines kept."""
    try:
        with open(AMS_HOSTS, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        lines = []
    keep = [line for line in lines if AMS_MARK not in line]
    if ip:
        keep += [f"{NAT_IP} {NAT_CHECK_HOSTS} {AMS_MARK}", f"{ip} {GAME_HOSTS} {AMS_MARK}"]
    if keep == lines:
        return
    if not keep:
        os.remove(AMS_HOSTS)
        return
    os.makedirs(os.path.dirname(AMS_HOSTS), exist_ok=True)
    with open(AMS_HOSTS, "w", encoding="utf-8") as f:
        f.write("\n".join(keep) + "\n")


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


def _bcat(ip=None, ca=""):
    try:
        share_bcat(ip, ca)
    except Exception as e:   # the game starts anyway
        log(f"BCAT: skipped ({type(e).__name__}: {e})")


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
        set_ams_hosts(None)
        _bcat()
        return _run(command, env)
    server, ip = pick_server(inv)
    if not ip:
        log(f"Could not look up the server {server}: Ryujinx starts without it")
        write_override(None)
        _bcat()
        return _run(command, env)
    ca = server_data(inv).get("ca", "")
    _bcat(ip, ca)
    if ca:
        env["SSL_CERT_FILE"] = _ca_bundle(ca)
    helper = []
    try:
        acct = fetch_account(server, inv, ca)
        if acct:
            # pointed at the server the way it was at Nextendo: signed in, with the account's country
            write_override(None)
            write_account(acct)
            set_ams_hosts(ip)
            env.update({"NEXTENDO_SERVER_IP": ip, "NEXTENDO_NAT_IP": NAT_IP})
        else:
            set_ams_hosts(None)
            write_override(ip)
        set_hosts(ip)
        log(f"online with the Emuendo server at {ip}")
        start_helper(helper_settings(server, ip, inv["code"], ca), started=helper)
        return _run(command, env)
    finally:
        set_hosts(None)
        set_ams_hosts(None)
        stop_helper(helper[0] if helper else None)
        log("game closed: server line and helper removed")


# --- BCAT ---------------------------------------------------------------------
# The data Nintendo's BCAT service delivered to a game. Nextendo's copy of it is gone, so it comes from
# (1) the same game's BCAT data in another Switch emulator's saves (Eden, Citron, Yuzu and the like keep
# it as plain folders), or (2) the Emuendo server (its bcat/<title> folder, /api/bcat/<title>).
# This build reads it from the game's BCAT save in the LibHac layout (directories.meta, files.meta and
# the files), or for the titles in SEED_TITLES from a plain folder. Data a game already has, other than
# Emuendo's, is left alone.

def _bcat_saves():
    """{title id: save folder} of the games' BCAT saves, from the save index (imkvdb.arc)."""
    try:
        with open(SAVE_INDEX, "rb") as f:
            data = f.read()
    except OSError:
        return {}
    if data[:4] != b"IMKV":
        return {}
    found, pos = {}, 12
    for _ in range(struct.unpack_from("<I", data, 8)[0]):
        if data[pos:pos + 4] != b"IMEN":
            break
        ksize, vsize = struct.unpack_from("<II", data, pos + 4)
        key, value = data[pos + 12:pos + 12 + ksize], data[pos + 12 + ksize:pos + 12 + ksize + vsize]
        pos += 12 + ksize + vsize
        if len(key) >= 0x21 and len(value) >= 8 and key[0x20] == BCAT_SAVE_TYPE:
            tid = struct.unpack_from("<Q", key, 0)[0]
            sid = struct.unpack_from("<Q", value, 0)[0]
            found[f"{tid:016x}"] = f"{BIS}/user/save/{sid:016x}"
    return found


def _bcat_name(name):
    """A BCAT directory or file name (up to 31 bytes, letters, digits, - _ .) or None."""
    return name if re.fullmatch(r"[A-Za-z0-9_.\-]{1,31}", name or "") and not name.startswith(".") else None


def _plain_tree(root):
    """{directory: {file: bytes}} from a plain BCAT folder (<directory>/<file>)."""
    tree = {}
    try:
        dirs = sorted(os.listdir(root))
    except OSError:
        return {}
    for d in dirs:
        if not _bcat_name(d) or not os.path.isdir(f"{root}/{d}"):
            continue
        files = {}
        for name in sorted(os.listdir(f"{root}/{d}")):
            path = f"{root}/{d}/{name}"
            if _bcat_name(name) and os.path.isfile(path):
                with open(path, "rb") as f:
                    files[name] = f.read()
        if files:
            tree[d] = files
    return tree


def _zip_tree(data):
    """{directory: {file: bytes}} from the server's package."""
    tree = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            parts = info.filename.split("/")
            if info.is_dir() or len(parts) != 2 or not all(_bcat_name(p) for p in parts):
                continue
            tree.setdefault(parts[0], {})[parts[1]] = z.read(info)
    return tree


def _cache_files(tree):
    """The LibHac delivery cache (what this build reads from a BCAT save): {relative path: bytes}."""
    out, dirs = {}, b""
    name32 = lambda n: n.encode().ljust(32, b"\0")
    for d in sorted(tree):
        meta, digests = struct.pack("<I", 1), b""
        for i, name in enumerate(sorted(tree[d]), 1):
            data = tree[d][name]
            digest = hashlib.md5(data).digest()
            digests += digest
            meta += name32(name) + struct.pack("<qq", i, len(data)) + digest + b"\0" * 64
            out[f"directories/{d}/files/{name}"] = data
        out[f"directories/{d}/files.meta"] = meta
        dirs += name32(d) + hashlib.md5(digests).digest() + b"\0" * 16
    out["directories.meta"] = struct.pack("<I", 1) + dirs
    return out


def _tree_hash(tree):
    h = hashlib.sha256()
    for d in sorted(tree):
        for name in sorted(tree[d]):
            h.update(f"{d}/{name}\0".encode() + hashlib.sha256(tree[d][name]).digest())
    return h.hexdigest()


def _local_bcat(tid):
    """The game's BCAT data from another Switch emulator's saves (the newest), or {}."""
    best, newest = {}, -1.0
    try:
        emulators = sorted(os.listdir(SAVES))
    except OSError:
        return {}
    for emu in emulators:
        for sub in ("save/save_system/bcat", "nand/system/save/bcat", "save_system/bcat", "system/save/bcat"):
            top = f"{SAVES}/{emu}/{sub}"
            try:
                names = os.listdir(top)
            except OSError:
                continue
            for name in names:
                if name.lower() != tid:
                    continue
                tree = _plain_tree(f"{top}/{name}")
                stamp = os.path.getmtime(f"{top}/{name}")
                if tree and stamp > newest:
                    best, newest = tree, stamp
    return best


def _server_bcat(ip, ca, tid, timeout=4):
    """The game's BCAT data from the Emuendo server, or {} if it has none. OSError if unreachable."""
    with socket.create_connection((ip, 443), timeout=timeout) as raw:
        with _ssl_context(ca).wrap_socket(raw, server_hostname="nextendo.network") as s:
            s.sendall(f"GET /api/bcat/{tid} HTTP/1.1\r\nHost: nextendo.network\r\n"
                      "User-Agent: emuendo-launcher\r\nConnection: close\r\n\r\n".encode())
            data = b""
            while len(data) < 64 << 20:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
    head, _, body = data.partition(b"\r\n\r\n")
    status = head.split(b"\r\n", 1)[0].split()
    if len(status) < 2 or status[1] != b"200":
        return {}
    try:
        return _zip_tree(body)
    except (zipfile.BadZipFile, ValueError):
        return {}


def _write_tree(root, files):
    """Writes {relative path: bytes} under root, replacing what an earlier copy left."""
    for name in ("directories", "directories.meta"):
        path = f"{root}/{name}"
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.remove(path)
    for rel, data in files.items():
        path = f"{root}/{rel}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)


def _seed_tree(root):
    return _plain_tree(root) if os.path.isdir(root) and not os.path.islink(root) else {}


def _bcat_targets():
    """(title, kind, folder): each BCAT save (its committed and working copies) and each seed folder."""
    out = []
    for tid, folder in sorted(_bcat_saves().items()):
        for copy in ("0", "1"):
            if os.path.isdir(f"{folder}/{copy}"):
                out.append((tid, "save", f"{folder}/{copy}"))
    for tid in SEED_TITLES:
        out.append((tid, "seed", f"{HOME}/bcat-seed/{tid}"))
    return out


def _bcat_free(kind, folder, mine):
    """Whether Emuendo may write there: nothing there yet, or what Emuendo wrote (unchanged)."""
    if kind == "seed":
        if os.path.islink(folder):
            return False
        have = _seed_tree(folder)
        return not have or _tree_hash(have) == mine
    meta = f"{folder}/directories.meta"
    if not os.path.exists(meta):
        return True
    return mine is not None and _cache_hash(folder) == mine


def _cache_hash(folder):
    """The hash of a delivery cache (LibHac layout), as _tree_hash of its contents."""
    tree = {}
    top = f"{folder}/directories"
    try:
        for d in os.listdir(top):
            files = f"{top}/{d}/files"
            tree[d] = {}
            for name in os.listdir(files):
                with open(f"{files}/{name}", "rb") as f:
                    tree[d][name] = f.read()
    except OSError:
        return None
    return _tree_hash(tree)


def share_bcat(ip=None, ca=""):
    """The games' BCAT data where this build reads it (see above). ip: the Emuendo server, or None to
    use only what is on this machine. Never stops a game: problems are logged."""
    state = read_json(BCAT_STATE) or {}
    written, misses = state.setdefault("written", {}), state.setdefault("misses", {})
    reachable, fetched, changed = ip is not None, {}, False

    # The Switch add-on Ryujinx's seed folders, where it has them (shared, like the updates and DLC)
    for tid in SEED_TITLES:
        theirs, mine = f"{RYUJINX_HOME}/bcat-seed/{tid}", f"{HOME}/bcat-seed/{tid}"
        if os.path.isdir(theirs) and _plain_tree(theirs) and not os.path.lexists(mine):
            os.makedirs(os.path.dirname(mine), exist_ok=True)
            os.symlink(theirs, mine)
            log(f"BCAT: {tid} shared with the Switch add-on's Ryujinx")

    for tid, kind, folder in _bcat_targets():
        mine = written.get(folder)
        if not _bcat_free(kind, folder, mine):
            continue
        tree = _local_bcat(tid)
        source = "another emulator's saves"
        if not tree and tid in fetched:
            tree, source = fetched[tid], "the Emuendo server"
        elif not tree and reachable and (mine is None or kind == "save") \
                and time.time() - misses.get(tid, 0) > BCAT_RETRY:
            try:
                tree = fetched[tid] = _server_bcat(ip, ca, tid)
            except (OSError, ssl.SSLError) as e:
                log(f"BCAT: the server could not be asked ({e})")
                reachable = False
                tree = {}
            if reachable and not tree:
                misses[tid] = time.time()
                changed = True
            source = "the Emuendo server"
        if not tree:
            continue
        want = _tree_hash(tree)
        there = _seed_tree(folder) if kind == "seed" else os.path.exists(f"{folder}/directories.meta")
        if want == mine and there:
            continue
        if kind == "seed":
            if os.path.isdir(folder):
                shutil.rmtree(folder)
            for d, files in tree.items():
                os.makedirs(f"{folder}/{d}", exist_ok=True)
                for name, data in files.items():
                    with open(f"{folder}/{d}/{name}", "wb") as f:
                        f.write(data)
        else:
            _write_tree(folder, _cache_files(tree))
        written[folder] = want
        misses.pop(tid, None)
        changed = True
        log(f"BCAT: {tid} ({sum(len(f) for f in tree.values())} files) from {source} -> {folder}")
    if changed:
        write_json(BCAT_STATE, state)


def forget_bcat():
    """The uninstaller: takes the BCAT data Emuendo wrote out of the saves again (where unchanged)."""
    state = read_json(BCAT_STATE) or {}
    written = state.get("written") or {}
    for folder, mine in list(written.items()):
        if "/bcat-seed/" in folder:
            continue   # in Emuendo's own settings folder, which the uninstaller asks about
        if os.path.isdir(folder) and _cache_hash(folder) == mine:
            _write_tree(folder, {})
            print(f"Removed Emuendo's BCAT data from {folder}")
        written.pop(folder)
    if os.path.exists(BCAT_STATE):
        write_json(BCAT_STATE, state)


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
    elif args == ["--forget-bcat"]:
        forget_bcat()
    else:
        sys.exit(f"usage: {sys.argv[0]} --play <command> | --add-emulator | --remove-emulator | --boot | --migrate | --forget-bcat")


if __name__ == "__main__":
    main()
