"""What Batocera's two launchers share for Open Arcade Loader: configgen
(generator/, Batocera 43 and earlier) and batocera-launch (launch/, 44 and
later). openarcadeloader.sh installs this file next to the one in use.

Follows the project's own configgen generator (GPL-3.0, tools/batocera/ in
github.com/openarcadeloader/openarcadeloader), which is made for the RGS build.
"""
from __future__ import annotations

import errno
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

APP_DIR = Path('/userdata/system/add-ons/openarcadeloader')
CONFIG_DIR = Path('/userdata/system/configs/openarcadeloader')
DECORATIONS = Path('/userdata/decorations')
LOADER = APP_DIR / 'arcade-loader'

HOTKEYS = {
    'name': 'openarcadeloader',
    # The launcher stops the game and quits on SIGTERM. Coin: player 1's (key 5).
    'keys': {'exit': '/bin/pkill -TERM -x arcade-loader', 'coin': 'KEY_5'},
}

# ES option -> (loader's environment setting, the values it takes)
_ENV_OPTIONS = {
    'wal_scaling': ('WAL_SCALING', ('0', 'fsr', 'sharp')),
    'wal_shader': ('WAL_SHADER', ('0', 'crt', 'crt-curved', 'scanlines')),
    'wal_fsr_sharpness': ('WAL_FSR_SHARPNESS', ('0', '25', '50', '80', '100')),
    'wal_crt_lines': ('WAL_CRT_LINES', ('auto', '224', '240', '288', '360', '480', '540')),
    'wal_crosshair': ('WAL_CROSSHAIR', ('0', '1')),
    'wal_freeplay': ('WAL_FREEPLAY', ('0', '1')),
    'wal_splitscreen': ('WAL_SPLITSCREEN', ('off', 'vertical', 'horizontal', 'monitors', 'overlay')),
    'wal_splitscreen_players': ('WAL_SPLITSCREEN_PLAYERS', ('1', '2', '3', '4')),
}


def _options(get, guns) -> dict:
    """The ES options as a loader profile: only what is set in ES, so a game's
    own setting stays unless the user picked another."""
    def switch(key):
        value = str(get(key) or '')
        return value == '1' if value in ('0', '1') else None

    profile: dict = {}
    if (reshade := switch('wal_reshade')) is not None:
        profile['reshade'] = reshade
    if (renderer := get('wal_renderer')) in ('dxvk', 'wined3d'):
        profile['dxvk'] = renderer == 'dxvk'

    # Batocera's Hotkey+Start quits the game, so not the loader's own Back+Start
    # (coin + start on an arcade panel with coin on Select)
    inputs: dict = {'exit_combo': []}
    if (mouse := switch('wal_mouse_guns')) is not None:
        inputs['guns_mouse'] = mouse
    if (keyboard := switch('wal_keyboard')) is not None:
        inputs['keyboard_enabled'] = keyboard
    profile['input'] = inputs

    # The Sinden border: Batocera's own light gun settings, unless set for the loader
    mode = get('bordersmode') or 'auto'
    if mode == 'auto':
        mode = get('controllers.guns.bordersmode') or 'auto'
    border = {'hidden': '0', 'force': '1'}.get(mode, 'auto')
    if (override := get('wal_sinden_border')) in ('auto', '0', '1'):
        border = override
    env = {
        'WAL_SINDEN_BORDER': border,
        'WAL_SINDEN_BORDER_SIZE': str(get('wal_sinden_border_size') or get('controllers.guns.borderssize') or 'medium'),
        'WAL_SINDEN_BORDER_COLOR': str(get('wal_sinden_border_color') or get('controllers.guns.borderscolor') or 'white'),
        'WAL_SINDEN_DETECTED': '1' if any(gun.needs_borders for gun in guns or ()) else '0',
    }
    if (aspect := get('keep_aspect_ratio')) in ('on', 'off'):
        env['WAL_KEEP_ASPECT_RATIO'] = '1' if aspect == 'on' else '0'
    for key, (name, values) in _ENV_OPTIONS.items():
        if (value := str(get(key) or '')) in values:
            env[name] = value
    profile['env'] = env

    # A few games ask for gamescope, which Batocera doesn't ship: they can't
    # start without it, so run them directly when it isn't installed.
    if shutil.which('gamescope') is None:
        profile['gamescope'] = {'enabled': False}
    return profile


def custom_bezel(get, system: str, name: str) -> Path | None:
    """The user's own bezel for this game, from the decoration set chosen in ES
    (any set, when none is chosen). System and default bezels aren't used: each
    game has its own picture shape."""
    chosen = get('bezel')
    if chosen == 'none':
        return None
    if chosen:
        sets = [DECORATIONS / chosen]
    elif DECORATIONS.is_dir():
        sets = sorted(d for d in DECORATIONS.iterdir() if d.is_dir())
    else:
        sets = []
    for directory in sets:
        for png in (directory / 'games' / system / f'{name}.png', directory / 'games' / f'{name}.png'):
            if png.is_file():
                return png
    return None


# Data folders of older dumps, which the loader renames when it starts a game
_OLD_DATA_DIRS = ('OpenParrot', 'TeknoParrot')


def _make_movable(game_dir: Path) -> None:
    """A folder that comes from a .squashfs can't be renamed through its writable
    layer (EXDEV), and the loader stops there. Replaces the old data folders with
    copies in that layer, which can be."""
    for name in _OLD_DATA_DIRS:
        old, copy = game_dir / name, game_dir / f'.{name}.bua'
        if copy.is_dir():   # an earlier start was cut short
            if old.is_dir():
                shutil.rmtree(copy)
            else:
                copy.rename(old)
        if not old.is_dir() or old.is_symlink():
            continue
        try:
            old.rename(copy)
        except OSError as e:
            if e.errno != errno.EXDEV:
                continue
            shutil.copytree(old, copy, symlinks=True)
            shutil.rmtree(old)
        copy.rename(old)


def game_command(get, system: str, name: str, rom, guns) -> list[str]:
    """<rom>: a game's .windowsloader / .linuxloader file, or its mounted image."""
    rom = Path(rom)
    _make_movable(rom if rom.is_dir() else rom.parent)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    layer = CONFIG_DIR / 'es-options.yaml'
    layer.write_text(json.dumps(_options(get, guns), indent=2) + '\n')   # JSON is YAML
    command = [str(LOADER), 'run', str(rom), '--root', str(APP_DIR), '--profile', str(layer)]
    if get('wal_bezel') == '0':
        command.append('--no-bezel')
    elif (bezel := custom_bezel(get, system, name)) is not None:
        command += ['--bezel', str(bezel)]
    return command


def gui_command() -> list[str]:
    return [str(LOADER), 'gui', '--root', str(APP_DIR)]


def environment(controllers, sdl_config: str) -> dict[str, str]:
    return {
        'SDL_GAMECONTROLLERCONFIG': sdl_config,
        'SDL_JOYSTICK_HIDAPI': '0',
        # ES's player order, player 1 first
        'WAL_PLAYER_PADS': ';'.join(c.device_path for c in controllers if c.device_path),
        # ES may run with HOME=/, which is in memory
        'XDG_CACHE_HOME': str(APP_DIR / 'cache'),
    }


def es_pads(controller_class, input_class, es_dirs) -> list:
    """Every pad set up in ES (the user's file first), for the loader's own
    window: ES passes no players outside a game."""
    pads: dict = {}
    for es_dir in es_dirs:
        conf = Path(es_dir) / 'es_input.cfg'
        if not conf.exists():
            continue
        for element in ET.parse(conf).getroot().iterfind('./inputConfig[@type="joystick"]'):
            guid, name = element.get('deviceGUID') or '', element.get('deviceName') or ''
            if guid and name and guid not in pads:
                pads[guid] = controller_class(
                    name=name, type='joystick', guid=guid, player_number=len(pads) + 1, index=len(pads),
                    real_name=name, device_path='', button_count=0, hat_count=0, axis_count=0,
                    inputs_=input_class.from_parent_element(element),
                )
    return list(pads.values())
