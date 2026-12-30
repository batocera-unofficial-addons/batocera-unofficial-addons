#!/usr/bin/env python3
"""Sets up the Switch 2 emulators (Eglantine and Lichii: the same code for
both) for a game started from EmulationStation, or for their own
window (F1 > Applications, which starts them through the launcher with the
rom "config", as Batocera's own F1 entries do). Called by the configgen
generators on Batocera 43 and earlier and by the batocera-launch emulators
on 44 and later: configure() returns the command and its environment.

Before a game:
- the eglantine_* options chosen in ES for the game or the system
  (es_features_switch2.cfg). An option left on its default in ES gets back
  the emulator's own value, the one set in its window, so the choices for one
  game don't leak into the next. If that value is changed in the emulator's
  window in the meantime, the new value is kept.
- the players' controllers, from the pads ES gives them, as Pro Controllers.
  eglantine_controllers picks how (CONTROLS > CONTROLLER MAPPING in ES):
    auto (default): from ES, until the controls are changed in the emulator's
        window (F1 > Applications); from then on the emulator's own are kept.
        Back to ES's: pick "From EmulationStation" once.
    es: from ES every time.
    emulator: never; always the emulator's own.
Games and F1 alike: what Batocera's emulators always set (no update checks,
no "are you sure?" on exit) and the folders:
- keys and firmware, shared by the three, in /userdata/bios/switch2 (keys/,
  nand-system/)
- saves, shared by the three, in /userdata/saves/switch2 (user/save)
- each emulator's data (installed updates and DLC, SD card, ...) in
  /userdata/saves/switch2/<emulator>, its settings in
  /userdata/system/configs/<emulator>

As a script (the installer and uninstaller):
  eglantine_config.py --setup    moves older folders into place, makes the
                                 ones missing
  eglantine_config.py --restore  puts back every emulator's own values for
                                 the options chosen in ES
"""
import json
import os
import sys

ADDON = "/userdata/system/add-ons/eglantine"
BIOS = "/userdata/bios/switch2"
SAVES = "/userdata/saves/switch2"
CONFIGS = "/userdata/system/configs"
CACHE = "/userdata/system/cache"
# Where earlier versions kept each emulator's settings and data
OLD_CONFIG = "/userdata/system/.config"
OLD_DATA = "/userdata/system/.local/share"
EMULATORS = ("eglantine", "lichii")
QT_CONFIG = f"{CONFIGS}/{{}}/qt-config.ini"
DATA = f"{SAVES}/{{}}"
STATE_FILE = f"{ADDON}/settings-state-{{}}.json"
LAUNCH = f"{ADDON}/eglantine-launch.sh"
PLAYERS = 8
# Games: a dump folder named <Game>.sw2, or a .nup (NX Package: base, updates
# and DLC in one file) or .nx (NX archive) file. Eglantine has no .nx loader
# (Lichii has), so an .nx game set to Eglantine starts in Lichii.
NO_NX = ("eglantine",)
NX_FALLBACK = "lichii"
# Each emulator's storage folders (qt-config.ini [Data Storage] key, folder
# in its data folder)
FOLDERS = (("nand_directory", "nand"), ("sdmc_directory", "sdmc"),
           ("load_directory", "load"), ("dump_directory", "dump"),
           ("tas_directory", "tas"))


def log(message):
    print(f"[switch2] {message}", flush=True)


def _get(config, key):
    """A config value as a string, or None: batocera-launch's config has
    get_str, configgen's system.config is a dict."""
    if config is None:
        return None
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
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    # Earlier versions kept only the options, at the top level
    if state and "options" not in state and "controls" not in state:
        state = {"options": state}
    return state


def _save_state(emulator, state):
    os.makedirs(ADDON, exist_ok=True)
    tmp = STATE_FILE.format(emulator) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, STATE_FILE.format(emulator))


# --- folders -----------------------------------------------------------------

def env():
    """The emulators' environment, for games and their F1 window alike."""
    return {
        "XDG_CONFIG_HOME": CONFIGS,
        "XDG_DATA_HOME": SAVES,
        "XDG_CACHE_HOME": CACHE,
        "QT_QPA_PLATFORM": "xcb",
        # Pads by their plain SDL GUID, as ES knows them. The emulators turn
        # these drivers on by name, which the general setting doesn't stop:
        # the Steam one takes the Steam Controller away from Batocera
        "SDL_JOYSTICK_HIDAPI": "0",
        "SDL_JOYSTICK_HIDAPI_STEAM": "0",
        "SDL_JOYSTICK_HIDAPI_SWITCH": "0",
        "SDL_JOYSTICK_HIDAPI_JOY_CONS": "0",
    }


def _link(link, target):
    """`link` -> `target`, unless something else is already there."""
    if os.path.islink(link) and os.readlink(link) != target:
        os.remove(link)
    if not os.path.lexists(link):
        os.makedirs(os.path.dirname(link), exist_ok=True)
        os.symlink(target, link)


def _move_into(src, dst):
    """Moves what `src` holds into `dst`, file by file, never replacing one;
    a link moves as a link. `src` goes once it is empty. True when it went."""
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


def _move_folder(old, target):
    if os.path.islink(old) or not os.path.isdir(old):
        return
    if _move_into(old, target):
        log(f"moved {old} to {target}")
    else:
        log(f"{old}: files also in {target} were left there")


def prepare(emulator):
    """The emulator's folders, made where missing: it goes back to its default
    folder for one that doesn't exist yet. Its keys and firmware are the
    shared ones."""
    data = DATA.format(emulator)
    for _key, folder in FOLDERS:
        if not os.path.lexists(f"{data}/{folder}"):
            os.makedirs(f"{data}/{folder}")
    for folder in ("keys", "nand-system"):
        os.makedirs(f"{BIOS}/{folder}", exist_ok=True)
    _link(f"{data}/keys", f"{BIOS}/keys")
    _link(f"{data}/nand/system", f"{BIOS}/nand-system")
    os.makedirs(f"{SAVES}/user/save", exist_ok=True)
    _link(f"{SAVES}/system", f"{BIOS}/nand-system")


def migrate():
    """By the installer: what earlier versions kept in ~/.config/<emulator>
    and ~/.local/share/<emulator> (or wherever an emulator's settings point
    its storage folders, such as an older fork's) moved to where the add-on
    keeps it. Renames only, nothing is copied or replaced."""
    for emulator in EMULATORS:
        config, data = f"{CONFIGS}/{emulator}", DATA.format(emulator)
        _move_folder(f"{OLD_CONFIG}/{emulator}", config)
        ini = QtIni(QT_CONFIG.format(emulator))
        for key, folder in FOLDERS:
            current = (ini.value("Data%20Storage", key) or "").strip('"')
            if (current.startswith(OLD_DATA + "/") and current != f"{data}/{folder}"
                    and os.path.realpath(current) == current):
                _move_folder(current, f"{data}/{folder}")
        _move_folder(f"{OLD_DATA}/{emulator}", data)
        # Controllers written from ES by earlier versions keep coming from ES
        # until changed in the emulator's window
        state = _load_state(emulator)
        if os.path.exists(STATE_FILE.format(emulator)) and "controls" not in state:
            state["controls"] = {"adopt": True}
            _save_state(emulator, state)


# --- settings ------------------------------------------------------------------

# ES option -> qt-config.ini (section, key). ES choice values are the
# emulator's own values (enum numbers or true/false), written unchanged.
OPTIONS = {
    "eglantine_console_mode": ("System", "use_docked_mode"),
    "eglantine_memory_layout": ("Core", "memory_layout_mode"),
    "eglantine_language": ("System", "language_index"),
    "eglantine_region": ("System", "region_index"),
    "eglantine_backend": ("Renderer", "backend"),
    "eglantine_resolution": ("Renderer", "resolution_setup"),
    "eglantine_vsync": ("Renderer", "use_vsync"),
    "eglantine_scaling_filter": ("Renderer", "scaling_filter"),
    "eglantine_fsr_sharpness": ("Renderer", "fsr_sharpening_slider"),
    "eglantine_anti_aliasing": ("Renderer", "anti_aliasing"),
    "eglantine_aspect_ratio": ("Renderer", "aspect_ratio"),
    "eglantine_frame_gen": ("Renderer", "frame_gen"),
    "eglantine_frame_gen_type": ("Renderer", "frame_gen_type"),
    "eglantine_frame_gen_multiplier": ("Renderer", "frame_gen_multiplier"),
    "eglantine_gpu_accuracy": ("Renderer", "gpu_accuracy"),
    "eglantine_dma_accuracy": ("Renderer", "dma_accuracy"),
    "eglantine_async_shaders": ("Renderer", "use_asynchronous_shaders"),
    "eglantine_disk_shader_cache": ("Renderer", "use_disk_shader_cache"),
    "eglantine_anisotropy": ("Renderer", "max_anisotropy"),
    "eglantine_astc_decode": ("Renderer", "accelerate_astc"),
    "eglantine_astc_recompression": ("Renderer", "astc_recompression"),
    "eglantine_vram_usage": ("Renderer", "vram_usage_mode"),
    "eglantine_nvdec": ("Renderer", "nvdec_emulation"),
    "eglantine_frame_pacing": ("Renderer", "frame_pacing_mode"),
    "eglantine_dyna_state": ("Renderer", "dyna_state"),
    "eglantine_cpu_accuracy": ("Cpu", "cpu_accuracy"),
    "eglantine_multicore": ("Core", "use_multi_core"),
    "eglantine_use_speed_limit": ("Core", "use_speed_limit"),
    "eglantine_speed_limit": ("Core", "speed_limit"),
}

# Switch button -> Batocera input, by position (Batocera's a is the right
# face button, as the Switch's A is)
BUTTONS = {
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
STICKS = {"lstick": "joystick1", "rstick": "joystick2"}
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
        """(index of the header, index after the section's last line)"""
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
        value = self.lines[i].split("=", 1)[1]
        j = self._find(section, key + "\\default")
        default = self.lines[j].split("=", 1)[1] if j is not None else None
        return [value, default]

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
                # At the end of the section, before its blank lines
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


def apply_options(ini, state, config):
    """Writes the ES options, and puts back the emulator's own value for those
    no longer chosen in ES."""
    options = state.setdefault("options", {})
    for option, (section, key) in OPTIONS.items():
        value = _get(config, option)
        if value in ("auto", "default"):
            value = None
        cur = ini.get(section, key)
        saved = options.get(option)
        if value is not None:
            # Remember the emulator's own value, unless this is still the value
            # written for an earlier game
            base = cur if saved is None or (cur and cur[0]) != saved["written"] else saved["base"]
            ini.set(section, key, value, "false")
            options[option] = {"base": base, "written": value}
            log(f"{section}/{key}={value} (from EmulationStation)")
        elif saved is not None:
            # Back to the emulator's own value, unless it was changed in the
            # emulator's window since
            if cur is not None and cur[0] == saved["written"]:
                if saved["base"] is None:
                    ini.remove(section, key)
                else:
                    ini.set(section, key, saved["base"][0], saved["base"][1])
            del options[option]


def apply_defaults(ini, emulator):
    """What Batocera's own emulators always set, and the folders."""
    ini.set("UI", "confirmStop", "2")  # Hotkey+Start (Alt+F4) never asks
    ini.set("UI", "confirmClose", "false")
    ini.set("UI", "firstStart", "false")
    ini.set("UI", "calloutFlags", "1")
    ini.set("UI", "enable_discord_presence", "false")
    ini.set("UI", "hideInactiveMouse", "true")
    ini.set("UI", "check_for_updates", "false")
    ini.set("WebService", "enable_telemetry", "false")
    ini.set("UI", "Screenshots\\screenshot_path", "/userdata/screenshots")
    data = DATA.format(emulator)
    for key, folder in FOLDERS:
        ini.set("Data%20Storage", key, f"{data}/{folder}")
    ini.set("Data%20Storage", "save_directory", SAVES)


# --- controllers ---------------------------------------------------------------

def _sdl_guid(guid):
    """The emulators know a pad by its SDL GUID with the name CRC (bytes 2-3)
    zeroed."""
    guid = str(guid or "").lower()
    return guid[:4] + "0000" + guid[8:] if len(guid) == 32 else guid


def _inputs(controller):
    """{name: input} with .type, .id and .value, whatever the Batocera version."""
    inputs = getattr(controller, "inputs", {}) or {}
    return inputs if isinstance(inputs, dict) else {i.name: i for i in inputs}


def _button(inp, ident):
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


def _stick(inputs, stick, ident):
    x, y = inputs.get(stick + "left"), inputs.get(stick + "up")
    if x is None or y is None or str(x.type) != "axis" or str(y.type) != "axis":
        return ""
    return f"engine:sdl,{ident},axis_x:{x.id},axis_y:{y.id},invert_x:+,invert_y:+"


def _players(controllers):
    """The pads, in player order."""
    if isinstance(controllers, dict):
        controllers = list(controllers.values())
    # Batocera 44 can list a keyboard too: not a pad
    pads = [c for c in controllers or [] if getattr(c, "type", "joystick") != "keyboard"]
    return sorted(pads, key=lambda c: int(getattr(c, "player_number", None) or getattr(c, "player", 0) or 0))


def apply_controllers(ini, controllers):
    """Player 1 to 8 from the pads ES gives the players, as Pro Controllers.
    The emulators tell two of the same pad apart by port, their order among
    the pads with that GUID."""
    seen = {}
    pads = _players(controllers)[:PLAYERS]
    for n, pad in enumerate(pads):
        guid = _sdl_guid(getattr(pad, "guid", ""))
        port = seen.get(guid, 0)
        seen[guid] = port + 1
        ident = f"port:{port},guid:{guid}"
        inputs = _inputs(pad)
        prefix = f"player_{n}_"
        for switch, name in BUTTONS.items():
            inp = inputs.get(name)
            if switch == "button_home":
                # A hotkey that is Select too would open HOME with every Select
                sel = inputs.get("select")
                if inp is not None and sel is not None and (inp.type, inp.id, inp.value) == (sel.type, sel.id, sel.value):
                    inp = None
            ini.set("Controls", prefix + switch, f'"{_button(inp, ident)}"')
        for switch, name in STICKS.items():
            ini.set("Controls", prefix + switch, f'"{_stick(inputs, name, ident)}"')
        motion = f'"engine:sdl,motion:0,{ident}"'
        ini.set("Controls", prefix + "motionleft", motion)
        ini.set("Controls", prefix + "motionright", motion)
        ini.set("Controls", prefix + "type", "0")
        ini.set("Controls", prefix + "connected", "true")
    for n in range(len(pads), PLAYERS):
        # Player 1 stays on with no pad, for the keyboard
        ini.set("Controls", f"player_{n}_connected", "true" if n == 0 else "false")
    log(f"{len(pads)} controller(s) from EmulationStation")


def _control_keys():
    keys = []
    for n in range(PLAYERS):
        keys += [f"player_{n}_{k}" for k in (*BUTTONS, *STICKS, "motionleft", "motionright", "type", "connected")]
    return keys


def controls(ini):
    return {k: ini.value("Controls", k) for k in _control_keys()}


def _params(value):
    """A mapping as its set of key:value params: the emulator may write them
    back in another order."""
    value = (value or "").strip().strip('"')
    return frozenset(p.strip() for p in value.split(",") if p.strip())


def same_controls(written, current):
    return all(_params(v) == _params(current.get(k)) for k, v in written.items())


def controller_mode(config):
    mode = (_get(config, "eglantine_controllers") or "").lower()
    if mode in ("auto", "es", "emulator"):
        return mode
    # Earlier versions' on/off setting: off was "as set up in the emulator"
    return "emulator" if _get(config, "eglantine_auto_controllers") in ("0", "false") else "auto"


def use_es_controls(mode, state, current):
    """Whether to write ES's controllers. `state` is what was last written
    from ES (or {"adopt": True})."""
    if mode in ("es", "emulator"):
        return mode == "es"
    if state.get("adopt"):
        return True
    if "written" in state:
        return same_controls(state["written"], current)
    # Nothing written from ES yet: ES's, unless the controls were set up in
    # the emulator's window
    return not any("engine:sdl" in (v or "") for v in current.values())


# --- entry points ----------------------------------------------------------------

def emulator_for(emulator, game):
    """The emulator to start: an .nx game set to Eglantine starts in Lichii."""
    if emulator in NO_NX and game.lower().endswith(".nx"):
        log(f"{emulator} can't open .nx archives, starting it with {NX_FALLBACK}")
        return NX_FALLBACK
    return emulator


def setup(emulator, config, controllers, game):
    """Writes the emulator's settings: for a game, for its window (game "")
    or, with game None, only its own values back (the uninstaller)."""
    if game is not None:
        prepare(emulator)
    ini = QtIni(QT_CONFIG.format(emulator))
    state = _load_state(emulator)
    apply_options(ini, state, config if game else None)
    if game is not None:
        apply_defaults(ini, emulator)
    if game:
        current = controls(ini)
        if _players(controllers) and use_es_controls(controller_mode(config), state.get("controls", {}), current):
            apply_controllers(ini, controllers)
            state["controls"] = {"written": controls(ini)}
        else:
            log("controls as set up in the emulator")
    ini.save()
    _save_state(emulator, state)


def configure(emulator, config, controllers, rom):
    """For the launchers (configgen's generator, batocera-launch's emulator):
    sets the emulator up for the game, or for its own window when rom is
    "config" (F1 > Applications). Returns (command, env)."""
    rom = str(rom or "")
    game = "" if rom == "config" else rom
    emulator = emulator_for(emulator, game)
    setup(emulator, config, controllers, game)
    log(f"{emulator}: {game or 'its own window'}")
    return [LAUNCH, emulator] + ([game] if game else []), env()


def main():
    args = sys.argv[1:]
    if args == ["--setup"]:
        migrate()
        for emulator in EMULATORS:
            prepare(emulator)
    elif args == ["--restore"]:
        for emulator in EMULATORS:
            if os.path.exists(QT_CONFIG.format(emulator)):
                setup(emulator, None, [], None)
    else:
        sys.exit(f"usage: {sys.argv[0]} --setup|--restore")


if __name__ == "__main__":
    main()
