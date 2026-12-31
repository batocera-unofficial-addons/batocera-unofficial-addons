#!/usr/bin/env python3
"""Sets up the Switch emulators for a game started from EmulationStation, or
for their own window (F1 > Applications, which starts them through the launcher
with the rom "config", as Batocera's own F1 entries do). Called by the
configgen generators on Batocera 43 and earlier and by the batocera-launch
emulators on 44 and later: configure() returns the command and its
environment.

The emulators are of two kinds, each set up the same way within its kind:
- Eden, Eden Nightly, Citron Neo and suyu (all from yuzu): qt-config.ini
- Ryujinx, Ryujinx Canary and Kenji-NX: Config.json
Each has its own settings and saves; only the keys are shared.

Before a game:
- the options of that emulator (eden_*, citron_*, ryujinx_*, ...) chosen in ES
  for the game or the system (es_features_switch.cfg). An option left on its default in ES gets back the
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
import re
import shutil
import subprocess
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

RYUJINX_TEMPLATE = f"{ADDON}/ryujinx-config.json"


class Yuzu:
    """An emulator from yuzu. It names its folders itself (`app`), in
    XDG_CONFIG_HOME and XDG_DATA_HOME: Eden Nightly, which calls itself eden
    too, gets parent folders of its own."""

    def __init__(self, name, app, options, own_parent=False):
        self.name = name
        sub = f"/{name}" if own_parent else ""
        self.config_home = CONFIGS + sub
        self.data_home = SAVES + sub
        self.cache_home = CACHE + sub
        self.home = f"{self.config_home}/{app}"
        self.ini = f"{self.home}/qt-config.ini"
        # The saves, with installed firmware, updates and DLC
        self.data = f"{self.data_home}/{app}"
        self.options = options


class Ryujinx:
    """Ryujinx or a fork of it. `folder` is its folder in configs."""

    def __init__(self, name, folder, options, backend="GamepadSDL3", template=None):
        self.name = name
        self.home = f"{CONFIGS}/{folder}"
        self.json = f"{self.home}/Config.json"
        # The saves, with installed firmware, updates and DLC
        self.bis = f"{SAVES}/{name}/bis"
        self.options = options
        self.backend = backend
        # What differs from ryujinx-config.json in a new Config.json
        self.template = template or {}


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
# settings in a folder of its own in /userdata/system/configs; its saves, with
# the installed firmware, updates and DLC, in one in /userdata/saves/switch,
# found through XDG_CONFIG_HOME/XDG_DATA_HOME (env()), a link
# (prepare_ryujinx()) or the command line; nothing in ~/.config. Firmware is installed in each
# emulator's own window (F1).

def env(emu):
    """The emulator's environment, for games and its F1 window alike."""
    common = {
        "XDG_CONFIG_HOME": CONFIGS,
        "XDG_CACHE_HOME": CACHE,
        # Pads by their plain SDL GUID, as ES knows them. The emulators turn
        # these drivers on by name, which the general setting doesn't stop:
        # the Steam one takes the Steam Controller away from Batocera
        "SDL_JOYSTICK_HIDAPI": "0",
        "SDL_JOYSTICK_HIDAPI_STEAM": "0",
        "SDL_JOYSTICK_HIDAPI_SWITCH": "0",
        "SDL_JOYSTICK_HIDAPI_JOY_CONS": "0",
    }
    if not isinstance(emu, Yuzu):
        return common
    return dict(common, XDG_CONFIG_HOME=emu.config_home, XDG_CACHE_HOME=emu.cache_home,
                XDG_DATA_HOME=emu.data_home, QT_QPA_PLATFORM="xcb",
                # Eden's AppImage would offer to update itself
                DISABLE_AUTO_UPDATES="1",
                # Eden's and Citron's AppImages wait up to 11 seconds to
                # unmount after closing, which holds up the return to ES
                REUSE_CHECK_DELAY="0")


def _link(link, target):
    """`link` -> `target`, unless something else is already there."""
    if os.path.islink(link) and os.readlink(link) != target:
        os.remove(link)
    if not os.path.lexists(link):
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(target, link)


# Eden's storage folders (qt-config.ini [Data Storage] key, folder in its data)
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


def prepare_yuzu(emu):
    # The data folder holds the NAND (saves, installed firmware, updates and
    # DLC) and SD card. These emulators go back to their default for a folder
    # that doesn't exist yet, so they are made first.
    for _key, folder in EDEN_FOLDERS:
        if not os.path.lexists(f"{emu.data}/{folder}"):
            os.makedirs(f"{emu.data}/{folder}")
    # suyu doesn't make this one itself, and then can't save the play time
    if not os.path.lexists(f"{emu.data}/play_time"):
        os.makedirs(f"{emu.data}/play_time")
    # The keys are read from the data folder
    _link(f"{emu.data}/keys", BIOS)


def prepare_ryujinx(emu):
    # Ryujinx keeps its saves, installed firmware, updates and DLC in its bis
    # folder: a link to the one in /userdata/saves/switch
    os.makedirs(emu.bis, exist_ok=True)
    _link(f"{emu.home}/bis", emu.bis)
    # Ryujinx reads the keys from its system folder, which also holds its user
    # profiles: copies of the keys, as Batocera's own Ryujinx has them
    system = f"{emu.home}/system"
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
    eden, ryujinx = EMULATORS["eden"], EMULATORS["ryujinx"]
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
    # Citron and suyu shared it through links: they get folders of their own
    for emu in (EMULATORS["citron"], EMULATORS["suyu"]):
        _unlink_home(emu.name, yuzu)
        for link in (emu.home, emu.data):
            if os.path.islink(link) and (os.path.realpath(link) == os.path.realpath(yuzu)
                                         or not os.path.exists(link)):
                os.remove(link)
                log(f"removed the link {link}")
    _unlink_home("eden", yuzu)
    if os.path.islink(eden.home) and os.path.realpath(eden.home) == os.path.realpath(yuzu):
        os.remove(eden.home)
    if not os.path.lexists(eden.home) and os.path.isdir(yuzu) and not os.path.islink(yuzu):
        os.rename(yuzu, eden.home)
        log(f"moved {yuzu} to {eden.home}")
    _link_keys = f"{eden.home}/keys"
    if os.path.islink(_link_keys):
        os.remove(_link_keys)  # the pack's link to its keys folder
    # Eden's data (NAND, SD card, ...) from configs/eden to its data folder.
    # An earlier version linked the data folder's ones to configs/eden; the
    # pack also kept Eden's play time, shaders and icons there.
    for folder in [f for _key, f in EDEN_FOLDERS] + list(EDEN_MORE_DATA):
        target = f"{eden.data}/{folder}"
        if os.path.islink(target) and os.path.realpath(target) == os.path.realpath(f"{eden.home}/{folder}"):
            os.remove(target)
        _move_folder(f"{eden.home}/{folder}", target)
    # Ryujinx: already in configs/Ryujinx; the pack linked its system folder
    # (keys and profiles) to its keys folder
    _unlink_home("Ryujinx", ryujinx.home)
    system = f"{ryujinx.home}/system"
    if os.path.islink(system):
        old = os.path.realpath(system)
        os.remove(system)
        os.makedirs(system)
        if os.path.isdir(old):
            for name in os.listdir(old):
                if not name.endswith(".keys") and os.path.isfile(f"{old}/{name}"):
                    shutil.copy2(f"{old}/{name}", f"{system}/{name}")
    # Ryujinx's bis folder (saves, ...) to /userdata/saves/switch/ryujinx
    bis = f"{ryujinx.home}/bis"
    if os.path.isdir(bis) and not os.path.islink(bis):
        _move_folder(bis, ryujinx.bis)
    for top in (ryujinx.home, ryujinx.bis):
        if os.path.isdir(top):
            own_by_root(top)


# --- controllers (every emulator) ---------------------------------------------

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


# --- Eden, Citron, suyu: qt-config.ini ----------------------------------------

# ES option -> qt-config.ini (section, key). ES choice values are the emulator's
# own values (enum numbers or true/false), written unchanged. The numbers differ
# between these emulators, so each has its own options in ES (its prefix).
YUZU_OPTIONS = {
    "console_mode": ("System", "use_docked_mode"),
    "memory_layout": ("Core", "memory_layout_mode"),
    "language": ("System", "language_index"),
    "region": ("System", "region_index"),
    "backend": ("Renderer", "backend"),
    "resolution": ("Renderer", "resolution_setup"),
    "vsync": ("Renderer", "use_vsync"),
    "scaling_filter": ("Renderer", "scaling_filter"),
    "fsr_sharpness": ("Renderer", "fsr_sharpening_slider"),
    "anti_aliasing": ("Renderer", "anti_aliasing"),
    "aspect_ratio": ("Renderer", "aspect_ratio"),
    "gpu_accuracy": ("Renderer", "gpu_accuracy"),
    "dma_accuracy": ("Renderer", "dma_accuracy"),
    "async_shaders": ("Renderer", "use_asynchronous_shaders"),
    "disk_shader_cache": ("Renderer", "use_disk_shader_cache"),
    "anisotropy": ("Renderer", "max_anisotropy"),
    "astc_decode": ("Renderer", "accelerate_astc"),
    "astc_recompression": ("Renderer", "astc_recompression"),
    "vram_usage": ("Renderer", "vram_usage_mode"),
    "nvdec": ("Renderer", "nvdec_emulation"),
    "frame_pacing": ("Renderer", "frame_pacing_mode"),
    "dyna_state": ("Renderer", "dyna_state"),
    "cpu_accuracy": ("Cpu", "cpu_accuracy"),
    "multicore": ("Core", "use_multi_core"),
    "use_speed_limit": ("Core", "use_speed_limit"),
    "speed_limit": ("Core", "speed_limit"),
}


def _prefixed(prefix, options, leave_out=(), **more):
    return {f"{prefix}_{k}": v for k, v in {**options, **more}.items() if k not in leave_out}


EDEN_OPTIONS = _prefixed("eden", YUZU_OPTIONS)
EDEN_NIGHTLY_OPTIONS = _prefixed("eden_nightly", YUZU_OPTIONS)
SUYU_OPTIONS = _prefixed("suyu", YUZU_OPTIONS)
# Citron is Vulkan only, and lacks some of Eden's settings
CITRON_OPTIONS = _prefixed("citron", YUZU_OPTIONS,
                           ("backend", "dma_accuracy", "vram_usage", "frame_pacing"),
                           dyna_state=("Renderer", "extended_dynamic_state"))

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


def eden_options(emu, ini, state, config):
    """Writes the ES options, and puts back the emulator's own value for those no
    longer chosen in ES."""
    options = state.setdefault("options", {})
    for option, (section, key) in emu.options.items():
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
            log(f"{emu.name}: {section}/{key}={value} (from EmulationStation)")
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


def pad_mappings(pads):
    """(pad, {qt-config.ini's name: mapping}) for each of ES's pads. Two of the
    same pad are told apart by port, their order among the pads with that
    GUID."""
    seen = {}
    for pad in pads:
        guid = _sdl_guid(getattr(pad, "guid", ""))
        port = seen.get(guid, 0)
        seen[guid] = port + 1
        ident = f"port:{port},guid:{guid}"
        inputs = _inputs(pad)
        mapping = {}
        for switch, name in EDEN_BUTTONS.items():
            inp = inputs.get(name)
            if switch == "button_home":
                # A hotkey that is Select too would open HOME with every Select
                sel = inputs.get("select")
                if inp is not None and sel is not None and (inp.type, inp.id, inp.value) == (sel.type, sel.id, sel.value):
                    inp = None
            mapping[switch] = _eden_button(inp, ident)
        for switch, name in EDEN_STICKS.items():
            mapping[switch] = _eden_stick(inputs, name, ident)
        mapping["motionleft"] = mapping["motionright"] = f"engine:sdl,motion:0,{ident}"
        yield pad, mapping


def eden_controllers(ini, pads):
    """Player 1 to 8 from ES's pads, as Pro Controllers."""
    for n, (_pad, mapping) in enumerate(pad_mappings(pads)):
        prefix = f"player_{n}_"
        for key, value in mapping.items():
            ini.set("Controls", prefix + key, f'"{value}"')
        ini.set("Controls", prefix + "type", "0")
        ini.set("Controls", prefix + "connected", "true")
    for n in range(len(pads), PLAYERS):
        ini.set("Controls", f"player_{n}_connected", "false")


def eden_defaults(emu, ini):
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
        ini.set("Data%20Storage", key, f"{emu.data}/{folder}")
    # The games folder, for updates and DLC installed next to the games
    if ini.value("UI", "Paths\\gamedirs\\size") is None:
        ini.set("UI", "Paths\\gamedirs\\1\\path", ROMS, None)
        ini.set("UI", "Paths\\gamedirs\\1\\deep_scan", "true")
        ini.set("UI", "Paths\\gamedirs\\1\\expanded", "true")
        ini.set("UI", "Paths\\gamedirs\\size", "1", None)


def configure_yuzu(emu, config, controllers, game):
    prepare_yuzu(emu)
    ini = QtIni(emu.ini)
    state = _load_state(emu.name)
    eden_options(emu, ini, state, config if game else None)
    if game is not None:
        eden_defaults(emu, ini)
    if game:
        pads = players(controllers)
        current = eden_controls(ini)
        # No SDL mapping at all yet (a new install, or the keyboard): ES's
        customized = any((v or "").find("engine:sdl") >= 0 for v in current.values())
        if pads and _decide(controller_mode(config), state.get("controls", {}), current, not customized, eden_same):
            eden_controllers(ini, pads)
            state["controls"] = {"written": eden_controls(ini)}
            log(f"{emu.name}: {len(pads)} controller(s) from EmulationStation")
        else:
            log(f"{emu.name}: controls as set up in the emulator")
    ini.save()
    _save_state(emu.name, state)
    return {}


# --- Ryujinx: Config.json -----------------------------------------------------

# ES option -> (Config.json key, how the ES value becomes the JSON value).
# Ryujinx writes some of its enums as names and some (vsync_mode, dram_size,
# hide_cursor) as numbers; the ES values are written the same way.
def _bool(v):
    return v in ("1", "true", "True")


RYUJINX_COMMON = {
    "console_mode": ("docked_mode", _bool),
    "memory": ("dram_size", int),
    "language": ("system_language", str),
    "region": ("system_region", str),
    "backend": ("graphics_backend", str),
    "resolution": ("res_scale", int),
    "vsync": ("vsync_mode", int),
    "aspect_ratio": ("aspect_ratio", str),
    "scaling_filter": ("scaling_filter", str),
    "fsr_sharpness": ("scaling_filter_level", int),
    "anti_aliasing": ("anti_aliasing", str),
    "anisotropy": ("max_anisotropy", float),
    "shader_cache": ("enable_shader_cache", _bool),
    "texture_recompression": ("enable_texture_recompression", _bool),
    "backend_threading": ("backend_threading", str),
    "pptc": ("enable_ptc", _bool),
    "memory_manager": ("memory_manager_mode", str),
}

RYUJINX_OPTIONS = _prefixed("ryujinx", RYUJINX_COMMON)
RYUJINX_CANARY_OPTIONS = _prefixed("ryujinx_canary", RYUJINX_COMMON)
KENJINX_OPTIONS = _prefixed("kenjinx", RYUJINX_COMMON)

_MISSING = "__missing__"


def ryujinx_load(emu):
    for path, changes in ((emu.json, {}), (RYUJINX_TEMPLATE, emu.template)):
        try:
            with open(path, encoding="utf-8") as f:
                return dict(json.load(f), **changes)
        except (OSError, ValueError):
            continue
    return None


def ryujinx_options(emu, conf, state, config):
    options = state.setdefault("options", {})
    for option, (key, convert) in emu.options.items():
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
            log(f"{emu.name}: {key}={value} (from EmulationStation)")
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


def _ryujinx_pad(pad_id, name, player, backend):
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
        "backend": backend,
        "id": pad_id,
        "name": name,
        "controller_type": "ProController",
        "player_index": f"Player{player}",
        "enable_dynamic_gamepad_swap": False,
    }


def ryujinx_controllers(emu, conf, pads):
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
        entries.append(_ryujinx_pad(pad_id, name, n, emu.backend))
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


def _screen_size():
    """The screen's (width, height) as shown, or None."""
    try:
        out = subprocess.run(["batocera-resolution", "currentResolution"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"(\d{3,5})x(\d{3,5})", out)
    return (int(found[1]), int(found[2])) if found else None


def ryujinx_defaults(conf, game):
    conf["enable_discord_integration"] = False
    conf["check_updates_on_start"] = False
    conf["show_confirm_exit"] = False
    conf["hide_cursor"] = 1  # on idle
    # On Batocera 44 (labwc) --fullscreen leaves games in a window of the size
    # it had last: that size is set to the screen's
    size = _screen_size() if game else None
    if size:
        conf["remember_window_state"] = True
        conf["window_startup"] = dict(conf.get("window_startup") or {},
                                      window_size_width=size[0], window_size_height=size[1],
                                      window_position_x=0, window_position_y=0,
                                      window_maximized=False)
    game_dirs = conf.get("game_dirs") or []
    if ROMS not in game_dirs:
        conf["game_dirs"] = game_dirs + [ROMS]
    # Updates and DLC, loaded from there by Ryujinx itself
    autoload = conf.get("autoload_dirs") or []
    if UPDATES not in autoload:
        conf["autoload_dirs"] = autoload + [UPDATES]


def ryujinx_save(emu, conf):
    os.makedirs(emu.home, exist_ok=True)
    tmp = emu.json + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(conf, f, indent=2)
    os.replace(tmp, emu.json)


def configure_ryujinx(emu, config, controllers, game):
    prepare_ryujinx(emu)
    conf = ryujinx_load(emu)
    state = _load_state(emu.name)
    env = {}
    if conf is None:
        # No Config.json and no template: it makes its own
        log(f"{emu.name}: no Config.json yet, it starts with its own settings")
        return env
    before = json.dumps(conf, sort_keys=True)
    ryujinx_options(emu, conf, state, config if game else None)
    if game is not None:
        ryujinx_defaults(conf, game)
    if game:
        pads = players(controllers)
        current = conf.get("input_config") or []
        customized = any(str(e.get("backend", "")).startswith("Gamepad") for e in current)
        if pads and _decide(controller_mode(config), state.get("controls", {}), current, not customized, ryujinx_same):
            state["controls"] = {"written": ryujinx_controllers(emu, conf, pads)}
            db = _sdl_db(pads)
            if db:
                env["SDL_GAMECONTROLLERCONFIG"] = db
            log(f"{emu.name}: {len(pads)} controller(s) from EmulationStation")
        else:
            log(f"{emu.name}: controls as set up in the emulator")
    if json.dumps(conf, sort_keys=True) != before or not os.path.exists(emu.json):
        ryujinx_save(emu, conf)
    _save_state(emu.name, state)
    return env


# --- the emulators ------------------------------------------------------------
# By the add-on's id, which is also its program's name in the add-on's folder.
# ES's name for each is "<id>-emu": the names an older Switch pack used for
# Eden and Ryujinx, so each game's emulator chosen in ES carries over.

EMULATORS = {e.name: e for e in (
    Yuzu("eden", "eden", EDEN_OPTIONS),
    Yuzu("eden-nightly", "eden", EDEN_NIGHTLY_OPTIONS, own_parent=True),
    Yuzu("citron", "citron", CITRON_OPTIONS),
    Yuzu("suyu", "suyu", SUYU_OPTIONS),
    Ryujinx("ryujinx", "Ryujinx", RYUJINX_OPTIONS),
    Ryujinx("ryujinx-canary", "Ryujinx-canary", RYUJINX_CANARY_OPTIONS),
    # Kenji-NX is still on SDL2 and an older Config.json version; it refuses
    # a newer one
    Ryujinx("kenjinx", "Kenji-NX", KENJINX_OPTIONS, "GamepadSDL2",
            {"version": 59, "audio_backend": "SDL2"}),
)}


# --- entry points -------------------------------------------------------------

def configure(es_name, config, controllers, rom):
    """For the launchers (configgen's generator, batocera-launch's emulator):
    sets the emulator up for the game, or for its own window when rom is
    "config" (F1 > Applications). Returns (command, env)."""
    emu = EMULATORS[es_name.removesuffix("-emu")]
    rom = str(rom or "")
    game = "" if rom == "config" else rom
    extra = _configure(emu, config, controllers, game)
    if isinstance(emu, Ryujinx):
        command = [sys.executable, f"{ADDON}/as-user.py", f"{ADDON}/{emu.name}/AppRun"]
        if emu.name != "ryujinx":
            command += ["-r", emu.home]
        if game:
            command += ["--fullscreen", game]
    else:
        command = [f"{ADDON}/{emu.name}.AppImage"]
        if game:
            command += ["-f", "-g", game]
    log(f"{emu.name}: {game or 'its own window'}")
    return command, dict(env(emu), **extra)


def _configure(emu, config, controllers, game):
    if isinstance(emu, Ryujinx):
        return configure_ryujinx(emu, config, controllers, game)
    return configure_yuzu(emu, config, controllers, game)


def settings_file(emu):
    return emu.json if isinstance(emu, Ryujinx) else emu.ini


def adopt_controls():
    # The emulators the older pack set up
    for name in ("eden", "ryujinx"):
        state = _load_state(name)
        state["controls"] = {"adopt": True}
        _save_state(name, state)


def main():
    args = sys.argv[1:]
    if args == ["--setup"]:
        migrate()
        for emu in EMULATORS.values():
            if isinstance(emu, Yuzu):
                prepare_yuzu(emu)
            else:
                prepare_ryujinx(emu)
    elif args == ["--adopt-controls"]:
        adopt_controls()
    elif args == ["--restore"]:
        for emu in EMULATORS.values():
            if os.path.exists(settings_file(emu)):
                _configure(emu, None, [], None)
    else:
        sys.exit(f"usage: {sys.argv[0]} --setup|--adopt-controls|--restore")


if __name__ == "__main__":
    main()
