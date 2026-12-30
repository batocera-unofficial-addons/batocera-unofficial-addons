#!/usr/bin/env python3
"""Sets up the Switch emulators (Eden and Ryujinx) for a game started from
EmulationStation, or for their own window (F1 > Applications, which starts
them through the launcher with the rom "config", as Batocera's own F1 entries
do). Called by the configgen generators on Batocera 43 and earlier and by the
batocera-launch emulators on 44 and later: configure() returns the command
and its environment.

Before a game:
- the eden_* / ryujinx_* options chosen in ES for the game or the system
  (es_features_switch.cfg). An option left on its default in ES gets back the
  emulator's own value, the one set in its window, so the choices for one game
  don't leak into the next. If that value is changed in the emulator's window
  in the meantime, the new value is kept.
- the players' controllers, from the pads ES gives them, as Pro Controllers.
  switch_controllers picks how (CONTROLS > CONTROLLER MAPPING in ES):
    auto (default): from ES, until the controls are changed in the emulator's
        window (F1 > Applications); from then on the emulator's own are kept.
        Back to ES's: pick "From EmulationStation" once.
    es: from ES every time.
    emulator: never; always the emulator's own.
Games and F1 alike: what Batocera's emulators always set (no update checks,
no "are you sure?" on exit, the games folder) and the folders (see folders).

As a script (the installer and uninstaller):
  switch_config.py --setup          moves older folders into place, makes
                                    the ones missing
  switch_config.py --adopt-controls the current controls count as ES's (after
                                    replacing an older pack that wrote them
                                    from ES itself)
  switch_config.py --restore        puts back every emulator's own values for
                                    the options chosen in ES
"""
import json
import os
import shutil
import sys

ADDON = "/userdata/system/add-ons/switch"
BIOS = "/userdata/bios/switch"
SAVES = "/userdata/saves/switch"
ROMS = "/userdata/roms/switch"
UPDATES = "/userdata/roms/switch_update"
CONFIGS = "/userdata/system/configs"
CACHE = "/userdata/system/cache"
HOME = "/userdata/system"
STATE_FILE = f"{ADDON}/state-{{}}.json"
PLAYERS = 8

EDEN_HOME = f"{CONFIGS}/eden"
EDEN_INI = f"{EDEN_HOME}/qt-config.ini"
RYUJINX_HOME = f"{CONFIGS}/Ryujinx"
RYUJINX_JSON = f"{RYUJINX_HOME}/Config.json"
RYUJINX_TEMPLATE = f"{ADDON}/ryujinx-config.json"
# Where the saves are, with installed firmware, updates and DLC
EDEN_DATA = f"{SAVES}/eden"
RYUJINX_BIS = f"{SAVES}/ryujinx/bis"

# ES's emulator names: the same names an older Switch pack used, so each
# game's emulator chosen in ES carries over
ES_NAMES = {"eden-emu": "eden", "ryujinx-emu": "ryujinx"}
EMULATORS = ("eden", "ryujinx")


# --- small helpers -----------------------------------------------------------

def log(message):
    print(f"[switch] {message}", flush=True)


def _get(config, key):
    """A config value as a string, or None: batocera-launch's config has
    get_str, configgen's system.config is a dict."""
    try:
        if hasattr(config, "get_str"):
            value = config.get_str(key, "")
        else:
            value = config.get(key)
    except Exception:
        return None
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _load_state(emulator):
    try:
        with open(STATE_FILE.format(emulator), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_state(emulator, state):
    os.makedirs(ADDON, exist_ok=True)
    tmp = STATE_FILE.format(emulator) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, STATE_FILE.format(emulator))


# --- folders -----------------------------------------------------------------
# The keys (prod.keys, title.keys) in /userdata/bios/switch; each emulator's
# settings in /userdata/system/configs (eden, Ryujinx); its saves, with the
# installed firmware, updates and DLC, in /userdata/saves/switch (eden,
# ryujinx), found through XDG_CONFIG_HOME/XDG_DATA_HOME (env()) and a link
# (prepare_ryujinx()); nothing in ~/.config. Firmware is installed in each
# emulator's own window (F1).

def env(emulator):
    """The emulator's environment, for games and its F1 window alike."""
    common = {
        "XDG_CONFIG_HOME": CONFIGS,
        "XDG_CACHE_HOME": CACHE,
        # Pads by their plain SDL GUID, as ES knows them
        "SDL_JOYSTICK_HIDAPI": "0",
    }
    if emulator == "ryujinx":
        return common
    return dict(common, XDG_DATA_HOME=SAVES, QT_QPA_PLATFORM="xcb",
                # Eden's AppImage would offer to update itself
                DISABLE_AUTO_UPDATES="1")


def _link(link, target):
    """`link` -> `target`, unless something else is already there."""
    if os.path.islink(link) and os.readlink(link) != target:
        os.remove(link)
    if not os.path.lexists(link):
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(target, link)


# Eden's storage folders (qt-config.ini [Data Storage] key, folder in EDEN_DATA)
EDEN_FOLDERS = (("nand_directory", "nand"), ("sdmc_directory", "sdmc"),
                ("load_directory", "load"), ("dump_directory", "dump"),
                ("tas_directory", "tas"))


def _move_into(src, dst):
    """Moves what `src` holds into `dst`, file by file, never replacing one;
    a link moves as a link (an older pack linked folders in Eden's NAND to
    its saves and firmware). `src` goes once it is empty. True when it went."""
    for root, dirs, files in os.walk(src):
        links = [d for d in dirs if os.path.islink(os.path.join(root, d))]
        for name in files + links:
            here = os.path.join(root, name)
            there = os.path.join(dst, os.path.relpath(here, src))
            if not os.path.lexists(there):
                os.makedirs(os.path.dirname(there), exist_ok=True)
                os.rename(here, there)
    for root, _dirs, _files in os.walk(src, topdown=False):
        try:
            os.rmdir(root)
        except OSError:
            pass
    return not os.path.lexists(src)


# Eden's other folders in its data folder, which an older pack kept with its
# settings
EDEN_MORE_DATA = ("amiibo", "crash_dumps", "icons", "play_time",
                  "screenshots", "shader")


def _move_folder(old, target):
    """`old` to `target`: a link (to a folder an older pack shared) moves as
    it is, when `target` is missing or empty; a folder's contents move."""
    if os.path.islink(old):
        if os.path.isdir(target) and not os.path.islink(target) and not os.listdir(target):
            os.rmdir(target)
        if not os.path.lexists(target):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            os.rename(old, target)
            log(f"moved {old} to {target}")
    elif os.path.isdir(old):
        if _move_into(old, target):
            log(f"moved {old} to {target}")
        else:
            log(f"{old}: files also in {target} were left there")


def prepare_eden():
    # Eden's data folder (XDG_DATA_HOME/eden) holds its NAND (saves, installed
    # firmware, updates and DLC) and SD card. Eden goes back to its default
    # for a folder that doesn't exist yet, so they are made first.
    for _key, folder in EDEN_FOLDERS:
        if not os.path.lexists(f"{EDEN_DATA}/{folder}"):
            os.makedirs(f"{EDEN_DATA}/{folder}")
    # Eden reads the keys from its data folder (XDG_DATA_HOME/eden/keys)
    _link(f"{EDEN_DATA}/keys", BIOS)


def prepare_ryujinx():
    # Ryujinx keeps its saves, installed firmware, updates and DLC in its bis
    # folder: a link to /userdata/saves/switch/ryujinx/bis
    os.makedirs(RYUJINX_BIS, exist_ok=True)
    _link(f"{RYUJINX_HOME}/bis", RYUJINX_BIS)
    # Ryujinx reads the keys from its system folder, which also holds its user
    # profiles: copies of the keys, as Batocera's own Ryujinx has them
    system = f"{RYUJINX_HOME}/system"
    os.makedirs(system, exist_ok=True)
    for name in ("prod.keys", "title.keys"):
        src, dst = f"{BIOS}/{name}", f"{system}/{name}"
        if os.path.isfile(src) and (not os.path.isfile(dst) or os.path.getmtime(src) > os.path.getmtime(dst)):
            shutil.copyfile(src, dst)


def own_by_root(top):
    """Ryujinx runs as root seen from outside its user namespace (as-user.py)
    but without root's right to write other users' files: whatever in its
    folder belongs to another user (left by an older Switch setup) is given to
    root. Run by the installer, not before each game."""
    for top in {top, *(os.path.realpath(os.path.join(r, d)) for r, ds, _ in os.walk(top)
                       for d in ds if os.path.islink(os.path.join(r, d)))}:
        for root, dirs, files in os.walk(top):
            for name in [root] + [os.path.join(root, n) for n in dirs + files]:
                try:
                    st = os.lstat(name)
                    if st.st_uid != 0 or st.st_gid != 0:
                        os.lchown(name, 0, 0)
                except OSError:
                    pass


def _unlink_home(name, target):
    """An older pack's link in the home folder to the emulator's folder."""
    for link in (f"{HOME}/.config/{name}", f"{HOME}/.local/share/{name}"):
        if os.path.islink(link) and os.path.realpath(link) == os.path.realpath(target):
            os.remove(link)


def migrate():
    """By the installer: the folders of the previous Switch pack, and of the
    add-on's versions that kept the saves in configs, moved to where the
    add-on keeps them. Renames only, nothing is copied or replaced."""
    # Keys from bios/switch/keys/ up to bios/switch
    old_keys = f"{BIOS}/keys"
    if os.path.isdir(old_keys) and not os.path.islink(old_keys):
        for name in os.listdir(old_keys):
            if name.endswith(".keys") and not os.path.lexists(f"{BIOS}/{name}"):
                shutil.move(f"{old_keys}/{name}", f"{BIOS}/{name}")
        try:
            if os.path.isfile(f"{old_keys}/_info.txt"):
                os.remove(f"{old_keys}/_info.txt")  # the pack's note
            os.rmdir(old_keys)
        except OSError:
            pass
    # Eden: the pack kept it in configs/yuzu, with configs/eden a link to it
    yuzu = f"{CONFIGS}/yuzu"
    _unlink_home("eden", yuzu)
    if os.path.islink(EDEN_HOME) and os.path.realpath(EDEN_HOME) == os.path.realpath(yuzu):
        os.remove(EDEN_HOME)
    if not os.path.lexists(EDEN_HOME) and os.path.isdir(yuzu) and not os.path.islink(yuzu):
        os.rename(yuzu, EDEN_HOME)
        log(f"moved {yuzu} to {EDEN_HOME}")
    _link_keys = f"{EDEN_HOME}/keys"
    if os.path.islink(_link_keys):
        os.remove(_link_keys)  # the pack's link to its keys folder
    # Eden's data (NAND, SD card, ...) from configs/eden to its data folder.
    # An earlier version linked the data folder's ones to configs/eden; the
    # pack also kept Eden's play time, shaders and icons there.
    for folder in [f for _key, f in EDEN_FOLDERS] + list(EDEN_MORE_DATA):
        target = f"{EDEN_DATA}/{folder}"
        if os.path.islink(target) and os.path.realpath(target) == os.path.realpath(f"{EDEN_HOME}/{folder}"):
            os.remove(target)
        _move_folder(f"{EDEN_HOME}/{folder}", target)
    # Ryujinx: already in configs/Ryujinx; the pack linked its system folder
    # (keys and profiles) to its keys folder
    _unlink_home("Ryujinx", RYUJINX_HOME)
    system = f"{RYUJINX_HOME}/system"
    if os.path.islink(system):
        old = os.path.realpath(system)
        os.remove(system)
        os.makedirs(system)
        if os.path.isdir(old):
            for name in os.listdir(old):
                if not name.endswith(".keys") and os.path.isfile(f"{old}/{name}"):
                    shutil.copy2(f"{old}/{name}", f"{system}/{name}")
    # Ryujinx's bis folder (saves, ...) to /userdata/saves/switch/ryujinx
    bis = f"{RYUJINX_HOME}/bis"
    if os.path.isdir(bis) and not os.path.islink(bis):
        _move_folder(bis, RYUJINX_BIS)
    for top in (RYUJINX_HOME, RYUJINX_BIS):
        if os.path.isdir(top):
            own_by_root(top)


# --- controllers (both emulators) ---------------------------------------------

def _inputs(pad):
    """{name: input} with .type, .id and .value, whatever the Batocera version."""
    inputs = getattr(pad, "inputs", {}) or {}
    return inputs if isinstance(inputs, dict) else {i.name: i for i in inputs}


def players(controllers):
    """The pads ES gives the players, in player order."""
    if isinstance(controllers, dict):
        controllers = list(controllers.values())
    # Batocera 44 can list a keyboard too: not a pad
    pads = [c for c in controllers or [] if getattr(c, "type", "joystick") != "keyboard"]
    pads.sort(key=lambda c: int(getattr(c, "player_number", None) or getattr(c, "player", 0) or 0))
    return pads[:PLAYERS]


def controller_mode(config):
    mode = (_get(config, "switch_controllers") or "auto").lower()
    return mode if mode in ("auto", "es", "emulator") else "auto"


def _decide(mode, state, current, ours_by_default, same=None):
    """Whether to write ES's controllers. `current` is what the emulator has
    now, `state` what was last written from ES (or {"adopt": True}); `same`
    tells whether the two are the same controls."""
    if mode == "es":
        return True
    if mode == "emulator":
        return False
    if state.get("adopt"):
        return True
    if "written" in state:
        return (same or (lambda a, b: a == b))(state["written"], current)
    return ours_by_default


# --- Eden: qt-config.ini ------------------------------------------------------

# ES option -> qt-config.ini (section, key). ES choice values are Eden's own
# values (enum numbers or true/false), written unchanged.
EDEN_OPTIONS = {
    "eden_console_mode": ("System", "use_docked_mode"),
    "eden_memory_layout": ("Core", "memory_layout_mode"),
    "eden_language": ("System", "language_index"),
    "eden_region": ("System", "region_index"),
    "eden_backend": ("Renderer", "backend"),
    "eden_resolution": ("Renderer", "resolution_setup"),
    "eden_vsync": ("Renderer", "use_vsync"),
    "eden_scaling_filter": ("Renderer", "scaling_filter"),
    "eden_fsr_sharpness": ("Renderer", "fsr_sharpening_slider"),
    "eden_anti_aliasing": ("Renderer", "anti_aliasing"),
    "eden_aspect_ratio": ("Renderer", "aspect_ratio"),
    "eden_gpu_accuracy": ("Renderer", "gpu_accuracy"),
    "eden_dma_accuracy": ("Renderer", "dma_accuracy"),
    "eden_async_shaders": ("Renderer", "use_asynchronous_shaders"),
    "eden_disk_shader_cache": ("Renderer", "use_disk_shader_cache"),
    "eden_anisotropy": ("Renderer", "max_anisotropy"),
    "eden_astc_decode": ("Renderer", "accelerate_astc"),
    "eden_astc_recompression": ("Renderer", "astc_recompression"),
    "eden_vram_usage": ("Renderer", "vram_usage_mode"),
    "eden_nvdec": ("Renderer", "nvdec_emulation"),
    "eden_frame_pacing": ("Renderer", "frame_pacing_mode"),
    "eden_dyna_state": ("Renderer", "dyna_state"),
    "eden_cpu_accuracy": ("Cpu", "cpu_accuracy"),
    "eden_multicore": ("Core", "use_multi_core"),
    "eden_use_speed_limit": ("Core", "use_speed_limit"),
    "eden_speed_limit": ("Core", "speed_limit"),
}

# Switch button -> Batocera input, by position (Batocera's a is the right face
# button, as the Switch's A is)
EDEN_BUTTONS = {
    "button_a": "a",
    "button_b": "b",
    "button_x": "x",
    "button_y": "y",
    "button_dup": "up",
    "button_ddown": "down",
    "button_dleft": "left",
    "button_dright": "right",
    "button_l": "pageup",
    "button_r": "pagedown",
    "button_zl": "l2",
    "button_zr": "r2",
    "button_lstick": "l3",
    "button_rstick": "r3",
    "button_plus": "start",
    "button_minus": "select",
    "button_home": "hotkey",
}
EDEN_STICKS = {"lstick": "joystick1", "rstick": "joystick2"}
HAT_DIRECTIONS = {"1": "up", "2": "right", "4": "down", "8": "left"}


class QtIni:
    """Line-based editing of qt-config.ini that keeps everything else as is.
    Each setting is two lines: key\\default=true|false and key=value."""

    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                self.lines = f.read().splitlines()
        except OSError:
            self.lines = []
        self.changed = False

    def _section(self, section):
        start = None
        for i, line in enumerate(self.lines):
            if line.strip() == f"[{section}]":
                start = i
            elif start is not None and line.startswith("["):
                return start, i
        return (start, len(self.lines)) if start is not None else (None, None)

    def _find(self, section, key):
        start, end = self._section(section)
        if start is None:
            return None
        for i in range(start + 1, end):
            if self.lines[i].startswith(key + "="):
                return i
        return None

    def value(self, section, key):
        i = self._find(section, key)
        return None if i is None else self.lines[i].split("=", 1)[1]

    def get(self, section, key):
        """[value, default flag] or None when the key is not there."""
        i = self._find(section, key)
        if i is None:
            return None
        j = self._find(section, key + "\\default")
        return [self.lines[i].split("=", 1)[1], self.lines[j].split("=", 1)[1] if j is not None else None]

    def set(self, section, key, value, default="false"):
        if self._section(section)[0] is None:
            if self.lines and self.lines[-1].strip():
                self.lines.append("")
            self.lines.append(f"[{section}]")
        for name, val in ((key + "\\default", default), (key, value)):
            if val is None:
                continue
            line = f"{name}={val}"
            i = self._find(section, name)
            if i is None:
                start, end = self._section(section)
                while end > start + 1 and not self.lines[end - 1].strip():
                    end -= 1
                self.lines.insert(end, line)
                self.changed = True
            elif self.lines[i] != line:
                self.lines[i] = line
                self.changed = True

    def remove(self, section, key):
        for name in (key, key + "\\default"):
            i = self._find(section, name)
            if i is not None:
                del self.lines[i]
                self.changed = True

    def save(self):
        if not self.changed:
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")
        os.replace(tmp, self.path)


def eden_options(ini, state, config):
    """Writes the ES options, and puts back Eden's own value for those no
    longer chosen in ES."""
    options = state.setdefault("options", {})
    for option, (section, key) in EDEN_OPTIONS.items():
        value = _get(config, option) if config is not None else None
        if value in ("auto", "default"):
            value = None
        cur = ini.get(section, key)
        saved = options.get(option)
        if value is not None:
            # Remember Eden's own value, unless this is still the value written
            # for an earlier game
            base = cur if saved is None or (cur and cur[0]) != saved["written"] else saved["base"]
            ini.set(section, key, value, "false")
            options[option] = {"base": base, "written": value}
            log(f"eden: {section}/{key}={value} (from EmulationStation)")
        elif saved is not None:
            if cur is not None and cur[0] == saved["written"]:
                if saved["base"] is None:
                    ini.remove(section, key)
                else:
                    ini.set(section, key, saved["base"][0], saved["base"][1])
            del options[option]


def _sdl_guid(guid):
    """Eden knows a pad by its SDL GUID with the name CRC (bytes 2-3) zeroed."""
    guid = str(guid or "").lower()
    return guid[:4] + "0000" + guid[8:] if len(guid) == 32 else guid


def _eden_button(inp, ident):
    if inp is None:
        return ""
    kind, value = str(inp.type), str(inp.value)
    if kind == "button":
        return f"engine:sdl,{ident},button:{inp.id}"
    if kind == "hat":
        return f"engine:sdl,{ident},hat:{inp.id},direction:{HAT_DIRECTIONS.get(value, 'up')}"
    if kind == "axis":
        invert = "-" if value.startswith("-") else "+"
        return f"engine:sdl,{ident},axis:{inp.id},threshold:0.5,invert:{invert}"
    return ""


def _eden_stick(inputs, stick, ident):
    x, y = inputs.get(stick + "left"), inputs.get(stick + "up")
    if x is None or y is None or str(x.type) != "axis" or str(y.type) != "axis":
        return ""
    return f"engine:sdl,{ident},axis_x:{x.id},axis_y:{y.id},invert_x:+,invert_y:+,deadzone:0.100000,range:1.000000"


def _eden_control_keys():
    keys = []
    for n in range(PLAYERS):
        keys += [f"player_{n}_{k}" for k in (*EDEN_BUTTONS, *EDEN_STICKS, "motionleft", "motionright", "type", "connected")]
    return keys


def eden_controls(ini):
    return {k: ini.value("Controls", k) for k in _eden_control_keys()}


def _eden_params(value):
    """A mapping as its set of key:value params: Eden may write them back in
    another order."""
    value = (value or "").strip().strip('"')
    return frozenset(p.strip() for p in value.split(",") if p.strip())


def eden_same(written, current):
    return all(_eden_params(v) == _eden_params(current.get(k)) for k, v in written.items())


def eden_controllers(ini, pads):
    """Player 1 to 8 from ES's pads, as Pro Controllers. Eden tells two of the
    same pad apart by port, their order among the pads with that GUID."""
    seen = {}
    for n, pad in enumerate(pads):
        guid = _sdl_guid(getattr(pad, "guid", ""))
        port = seen.get(guid, 0)
        seen[guid] = port + 1
        ident = f"port:{port},guid:{guid}"
        inputs = _inputs(pad)
        prefix = f"player_{n}_"
        for switch, name in EDEN_BUTTONS.items():
            inp = inputs.get(name)
            if switch == "button_home":
                # A hotkey that is Select too would open HOME with every Select
                sel = inputs.get("select")
                if inp is not None and sel is not None and (inp.type, inp.id, inp.value) == (sel.type, sel.id, sel.value):
                    inp = None
            ini.set("Controls", prefix + switch, f'"{_eden_button(inp, ident)}"')
        for switch, name in EDEN_STICKS.items():
            ini.set("Controls", prefix + switch, f'"{_eden_stick(inputs, name, ident)}"')
        motion = f'"engine:sdl,motion:0,{ident}"'
        ini.set("Controls", prefix + "motionleft", motion)
        ini.set("Controls", prefix + "motionright", motion)
        ini.set("Controls", prefix + "type", "0")
        ini.set("Controls", prefix + "connected", "true")
    for n in range(len(pads), PLAYERS):
        ini.set("Controls", f"player_{n}_connected", "false")


def eden_defaults(ini):
    """What Batocera's own Switch emulators always set."""
    ini.set("UI", "fullscreen", "true")
    ini.set("UI", "confirmStop", "2")
    ini.set("UI", "confirmClose", "false")
    ini.set("UI", "firstStart", "false")
    ini.set("UI", "calloutFlags", "1")
    ini.set("UI", "enable_discord_presence", "false")
    ini.set("UI", "hideInactiveMouse", "true")
    ini.set("UI", "check_for_updates", "false")
    ini.set("WebService", "enable_telemetry", "false")
    ini.set("UI", "Screenshots\\screenshot_path", "/userdata/screenshots")
    # Its NAND (saves, installed firmware, updates, DLC), SD card, mods and
    # dumps in its data folder in /userdata/saves/switch
    for key, folder in EDEN_FOLDERS:
        ini.set("Data%20Storage", key, f"{EDEN_DATA}/{folder}")
    # The games folder, for updates and DLC installed next to the games
    if ini.value("UI", "Paths\\gamedirs\\size") is None:
        ini.set("UI", "Paths\\gamedirs\\1\\path", ROMS, None)
        ini.set("UI", "Paths\\gamedirs\\1\\deep_scan", "true")
        ini.set("UI", "Paths\\gamedirs\\1\\expanded", "true")
        ini.set("UI", "Paths\\gamedirs\\size", "1", None)


def configure_eden(config, controllers, game):
    prepare_eden()
    ini = QtIni(EDEN_INI)
    state = _load_state("eden")
    eden_options(ini, state, config if game else None)
    if game is not None:
        eden_defaults(ini)
    if game:
        pads = players(controllers)
        current = eden_controls(ini)
        # No SDL mapping at all yet (a new Eden, or the keyboard): ES's
        customized = any((v or "").find("engine:sdl") >= 0 for v in current.values())
        if pads and _decide(controller_mode(config), state.get("controls", {}), current, not customized, eden_same):
            eden_controllers(ini, pads)
            state["controls"] = {"written": eden_controls(ini)}
            log(f"eden: {len(pads)} controller(s) from EmulationStation")
        else:
            log("eden: controls as set up in Eden")
    ini.save()
    _save_state("eden", state)


# --- Ryujinx: Config.json -----------------------------------------------------

# ES option -> (Config.json key, how the ES value becomes the JSON value).
# Ryujinx writes some of its enums as names and some (vsync_mode, dram_size,
# hide_cursor) as numbers; the ES values are written the same way.
def _bool(v):
    return v in ("1", "true", "True")


RYUJINX_OPTIONS = {
    "ryujinx_console_mode": ("docked_mode", _bool),
    "ryujinx_memory": ("dram_size", int),
    "ryujinx_language": ("system_language", str),
    "ryujinx_region": ("system_region", str),
    "ryujinx_backend": ("graphics_backend", str),
    "ryujinx_resolution": ("res_scale", int),
    "ryujinx_vsync": ("vsync_mode", int),
    "ryujinx_aspect_ratio": ("aspect_ratio", str),
    "ryujinx_scaling_filter": ("scaling_filter", str),
    "ryujinx_fsr_sharpness": ("scaling_filter_level", int),
    "ryujinx_anti_aliasing": ("anti_aliasing", str),
    "ryujinx_anisotropy": ("max_anisotropy", float),
    "ryujinx_shader_cache": ("enable_shader_cache", _bool),
    "ryujinx_texture_recompression": ("enable_texture_recompression", _bool),
    "ryujinx_backend_threading": ("backend_threading", str),
    "ryujinx_pptc": ("enable_ptc", _bool),
    "ryujinx_memory_manager": ("memory_manager_mode", str),
}

_MISSING = "__missing__"


def ryujinx_load():
    for path in (RYUJINX_JSON, RYUJINX_TEMPLATE):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return None


def ryujinx_options(conf, state, config):
    options = state.setdefault("options", {})
    for option, (key, convert) in RYUJINX_OPTIONS.items():
        raw = _get(config, option) if config is not None else None
        if raw in ("auto", "default"):
            raw = None
        value = None
        if raw is not None:
            try:
                value = convert(raw)
            except ValueError:
                value = None
        cur = conf.get(key, _MISSING)
        saved = options.get(option)
        if value is not None:
            base = cur if saved is None or cur != saved["written"] else saved["base"]
            conf[key] = value
            options[option] = {"base": base, "written": value}
            log(f"ryujinx: {key}={value} (from EmulationStation)")
        elif saved is not None:
            if cur == saved["written"]:
                if saved["base"] == _MISSING:
                    conf.pop(key, None)
                else:
                    conf[key] = saved["base"]
            del options[option]


def ryujinx_pad_id(guid, index):
    """Ryujinx's id for a pad: its order among the pads with the same GUID,
    then the SDL GUID as a .NET Guid with the name CRC zeroed."""
    g = str(guid or "").lower()
    if len(g) != 32:
        return None
    return f"{index}-0000{g[2:4]}{g[0:2]}-{g[10:12]}{g[8:10]}-{g[12:16]}-{g[16:20]}-{g[20:32]}"


def _ryujinx_pad(pad_id, name, player):
    # Ryujinx's own defaults for a gamepad (InputConfigDefaults), positional:
    # the Switch's A is the right face button
    return {
        "left_joycon_stick": {"joystick": "Left", "invert_stick_x": False, "invert_stick_y": False,
                              "rotate90_cw": False, "stick_button": "LeftStick"},
        "right_joycon_stick": {"joystick": "Right", "invert_stick_x": False, "invert_stick_y": False,
                               "rotate90_cw": False, "stick_button": "RightStick"},
        "deadzone_left": 0.1,
        "deadzone_right": 0.1,
        "range_left": 1,
        "range_right": 1,
        "trigger_threshold": 0.5,
        "motion": {"motion_backend": "GamepadDriver", "sensitivity": 100, "gyro_deadzone": 1, "enable_motion": True},
        "rumble": {"strong_rumble": 1, "weak_rumble": 1, "enable_rumble": True, "use_hd_rumble": False},
        "led": {"enable_led": False, "turn_off_led": False, "use_rainbow": False, "led_color": 0},
        "left_joycon": {"button_minus": "Minus", "button_l": "LeftShoulder", "button_zl": "LeftTrigger",
                        "button_sl": "SingleLeftTrigger0", "button_sr": "SingleRightTrigger0",
                        "dpad_up": "DpadUp", "dpad_down": "DpadDown", "dpad_left": "DpadLeft", "dpad_right": "DpadRight"},
        "right_joycon": {"button_plus": "Plus", "button_r": "RightShoulder", "button_zr": "RightTrigger",
                         "button_sl": "SingleLeftTrigger1", "button_sr": "SingleRightTrigger1",
                         "button_x": "Y", "button_b": "A", "button_y": "X", "button_a": "B"},
        "version": 1,
        "backend": "GamepadSDL3",
        "id": pad_id,
        "name": name,
        "controller_type": "ProController",
        "player_index": f"Player{player}",
        "enable_dynamic_gamepad_swap": False,
    }


def ryujinx_controllers(conf, pads):
    entries = []
    seen = {}
    for n, pad in enumerate(pads, start=1):
        guid = str(getattr(pad, "guid", "") or "").lower()
        index = seen.get(guid, 0)
        seen[guid] = index + 1
        pad_id = ryujinx_pad_id(guid, index)
        if pad_id is None:
            continue
        name = str(getattr(pad, "real_name", None) or getattr(pad, "name", "") or "Gamepad")
        entries.append(_ryujinx_pad(pad_id, name, n))
    conf["input_config"] = entries
    # Who plays with what: from input_config alone
    conf["player_input_assignments"] = []
    return entries


def ryujinx_same(written, current):
    """Whether Ryujinx still has the controls written from ES: what Ryujinx
    adds to them when it saves its settings doesn't count."""
    if isinstance(written, dict):
        return isinstance(current, dict) and all(k in current and ryujinx_same(v, current[k]) for k, v in written.items())
    if isinstance(written, list):
        return isinstance(current, list) and len(written) == len(current) and all(map(ryujinx_same, written, current))
    if isinstance(written, (int, float)) and not isinstance(written, bool) and isinstance(current, (int, float)):
        return float(written) == float(current)
    return written == current


def _sdl_db(pads):
    """The pads' mappings from ES, for SDL (SDL_GAMECONTROLLERCONFIG), as
    Batocera's own SDL emulators pass them."""
    lines = []
    for pad in pads:
        make = getattr(pad, "generate_sdl_game_db_line", None)
        if make is None:
            continue
        try:
            lines.append(make())
        except Exception:
            continue
    return "\n".join(lines)


def ryujinx_defaults(conf):
    conf["enable_discord_integration"] = False
    conf["check_updates_on_start"] = False
    conf["show_confirm_exit"] = False
    conf["hide_cursor"] = 1  # on idle
    game_dirs = conf.get("game_dirs") or []
    if ROMS not in game_dirs:
        conf["game_dirs"] = game_dirs + [ROMS]
    # Updates and DLC, loaded from there by Ryujinx itself
    autoload = conf.get("autoload_dirs") or []
    if UPDATES not in autoload:
        conf["autoload_dirs"] = autoload + [UPDATES]


def ryujinx_save(conf):
    os.makedirs(RYUJINX_HOME, exist_ok=True)
    tmp = RYUJINX_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(conf, f, indent=2)
    os.replace(tmp, RYUJINX_JSON)


def configure_ryujinx(config, controllers, game):
    prepare_ryujinx()
    conf = ryujinx_load()
    state = _load_state("ryujinx")
    env = {}
    if conf is None:
        # No Config.json and no template: Ryujinx makes its own
        log("ryujinx: no Config.json yet, Ryujinx starts with its own settings")
        return env
    before = json.dumps(conf, sort_keys=True)
    ryujinx_options(conf, state, config if game else None)
    if game is not None:
        ryujinx_defaults(conf)
    if game:
        pads = players(controllers)
        current = conf.get("input_config") or []
        customized = any(str(e.get("backend", "")).startswith("Gamepad") for e in current)
        if pads and _decide(controller_mode(config), state.get("controls", {}), current, not customized, ryujinx_same):
            state["controls"] = {"written": ryujinx_controllers(conf, pads)}
            db = _sdl_db(pads)
            if db:
                env["SDL_GAMECONTROLLERCONFIG"] = db
            log(f"ryujinx: {len(pads)} controller(s) from EmulationStation")
        else:
            log("ryujinx: controls as set up in Ryujinx")
    if json.dumps(conf, sort_keys=True) != before or not os.path.exists(RYUJINX_JSON):
        ryujinx_save(conf)
    _save_state("ryujinx", state)
    return env


# --- entry points -------------------------------------------------------------

def configure(es_name, config, controllers, rom):
    """For the launchers (configgen's generator, batocera-launch's emulator):
    sets the emulator up for the game, or for its own window when rom is
    "config" (F1 > Applications). Returns (command, env)."""
    emulator = ES_NAMES.get(es_name, es_name)
    rom = str(rom or "")
    game = "" if rom == "config" else rom
    if emulator == "ryujinx":
        extra = configure_ryujinx(config, controllers, game)
        command = [sys.executable, f"{ADDON}/as-user.py", f"{ADDON}/ryujinx/AppRun"]
        if game:
            command += ["--fullscreen", game]
    else:
        emulator, extra = "eden", {}
        configure_eden(config, controllers, game)
        command = [f"{ADDON}/eden.AppImage"]
        if game:
            command += ["-f", "-g", game]
    log(f"{emulator}: {game or 'its own window'}")
    return command, dict(env(emulator), **extra)


def adopt_controls():
    for emulator in EMULATORS:
        state = _load_state(emulator)
        state["controls"] = {"adopt": True}
        _save_state(emulator, state)


def main():
    args = sys.argv[1:]
    if args == ["--setup"]:
        migrate()
        prepare_eden()
        prepare_ryujinx()
    elif args == ["--adopt-controls"]:
        adopt_controls()
    elif args == ["--restore"]:
        configure_eden(None, [], None)
        if os.path.exists(RYUJINX_JSON):
            configure_ryujinx(None, [], None)
    else:
        sys.exit(f"usage: {sys.argv[0]} --setup|--adopt-controls|--restore")


if __name__ == "__main__":
    main()
