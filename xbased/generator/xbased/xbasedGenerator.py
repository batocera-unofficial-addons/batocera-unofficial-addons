from __future__ import annotations

import os
from pathlib import Path

from ... import Command
from ...controller import generate_sdl_game_controller_config
from ..Generator import Generator

_LAUNCHER = '/userdata/system/add-ons/xbased/launcher'
_IMAGES = ('.iso', '.xiso', '.chd')

# Started by EmulationStation on Wayland (Batocera's x86-64-v3 image), where
# xbased's X11 frame window runs through XWayland and its game window didn't
# get the focus, so xbased muted the game as one in the background (only its
# menu sound was heard):
# - frame=0: the game in its own window, as xemu's is
# - mutebg=0: the game's sound on even when its window isn't in front
# The Xorg images weren't affected, so there nothing changes.
def es_options() -> list[str]:
    if 'WAYLAND_DISPLAY' in os.environ:
        return ['fullscreen=1', 'frame=0', 'mutebg=0']
    return ['fullscreen=1']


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
    """es_options(), then each batocera.conf key xbased_<option> (the ES options
    in es_features_xbased.cfg, or set by hand) as xbased's <option>=<value>."""
    opts = es_options()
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
                'exit': ['KEY_LEFTALT', 'KEY_F4'],
                'menu': 'KEY_F1',
                'pause': 'KEY_F2',
                'save_state': 'KEY_F5',
                'restore_state': 'KEY_F8',
                'fastforward': 'KEY_TAB',
            },
        }
