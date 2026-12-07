from __future__ import annotations

from pathlib import Path

from ... import Command
from ...controller import generate_sdl_game_controller_config
from ..Generator import Generator

_LAUNCHER = '/userdata/system/add-ons/xbased/launcher'
_IMAGES = ('.iso', '.xiso', '.chd')

# Started by EmulationStation:
# - frame=0: the game in its own window (as xemu's is), which gets the focus,
#   so the keyboard hotkeys reach it; inside xbased's frame window it didn't
# - mutebg=0: the game's sound on even when its window isn't in front
#   (xbased mutes a game in the background, and only its menu sound was heard)
# Hotkey + Start: SIGTERM, which xbased takes as a quit, and a kill if it's
# still running after 5 seconds. Alt+F4 only reached xbased with the focus.
_ES_OPTIONS = ['fullscreen=1', 'frame=0', 'mutebg=0']
# xbased names its process "window" while a game runs, so it's found by the
# program's path inside the AppImage, which stays the same.
_GAME = "'/usr/bin/xbased( |$)'"
_EXIT = (f'pkill -TERM -f {_GAME}; for i in 1 2 3 4 5; do pgrep -f {_GAME} >/dev/null || exit 0; sleep 1; done; '
         f'pkill -KILL -f {_GAME}')


def game_path(rom) -> Path:
    """A disc image, or a folder with default.xbe (a .squashfs game is a folder)."""
    rom = Path(rom)
    if rom.is_dir() and not (rom / 'default.xbe').exists():
        for ext in _IMAGES:
            found = sorted(rom.rglob(f'*{ext}'))
            if found:
                return found[0]
    return rom


def options(config) -> list[str]:
    """_ES_OPTIONS, then each batocera.conf key xbased_<option> (the ES options
    in es_features_xbased.cfg, or set by hand) as xbased's <option>=<value>."""
    opts = list(_ES_OPTIONS)
    for key in sorted(config):
        if isinstance(key, str) and key.startswith('xbased_') and len(key) > 7:
            value = str(config.get(key, '') or '').strip()
            if value:
                opts.append(f'{key[7:]}={value}')
    return opts


def game_ratio(get) -> float:
    """The picture's shape, for Batocera's bezels: 16:9 when it's set to 16:9 or
    stretched, or left to the game with the console set to widescreen."""
    aspect = get('xbased_aspect') or 'auto'
    if aspect in ('16:9', 'stretch') or (aspect == 'auto' and get('xbased_widescreen') == '1'):
        return 16 / 9
    return 4 / 3


# configgen generator for xbased (Batocera 43 and earlier; 44 and later use
# the batocera-launch emulator in launch/). BUA's usercustomize.py hook adds
# add-ons/*/generator to configgen.generators, and configgen finds this as
# xbased.xbasedGenerator.XbasedGenerator. It starts xbased through the add-on's
# launcher, which keeps xbased's settings, saves and states in
# /userdata/system/configs/xbased.
class XbasedGenerator(Generator):

    def generate(self, system, rom, playersControllers, metadata, guns, wheels, gameResolution):
        return Command.Command(
            array=[_LAUNCHER, str(game_path(rom)), *options(system.config)],
            env={
                'SDL_JOYSTICK_HIDAPI': '0',
                'SDL_GAMECONTROLLERCONFIG': generate_sdl_game_controller_config(playersControllers),
            },
        )

    def getInGameRatio(self, config, gameResolution, rom):
        return game_ratio(config.get)

    def getHotkeysContext(self):
        return {
            'name': 'xbased',
            'keys': {
                'exit': _EXIT,
                'menu': 'KEY_F1',
                'pause': 'KEY_F2',
                'save_state': 'KEY_F5',
                'restore_state': 'KEY_F8',
                'fastforward': 'KEY_TAB',
            },
        }
