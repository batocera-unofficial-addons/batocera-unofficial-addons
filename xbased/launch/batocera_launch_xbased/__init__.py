from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator

if TYPE_CHECKING:
    from batocera_launch import HotkeysContext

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


def game_path(rom: Path) -> Path:
    """A disc image, or a folder with default.xbe (a .squashfs game is a folder)."""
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
            value = str(config.get(key) or '').strip()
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


# batocera-launch emulator for xbased (Batocera 44 and later).
# xbased.sh registers it as the "xbased" entry point. It starts xbased
# through the add-on's launcher, which keeps xbased's settings, saves and
# states in /userdata/system/configs/xbased.
@cached_dataclass
class Xbased(Emulator):
    needs_sdl_game_controller_config = True

    @cached_property
    def hotkeygen_context(self) -> HotkeysContext:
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

    @cached_property
    def in_game_ratio(self) -> float:
        return game_ratio(lambda key: self.config.get_str(key))

    async def configure(self) -> Command:
        return Command(
            [_LAUNCHER, str(game_path(Path(self.rom))), *options(self.config)],
            env={'SDL_JOYSTICK_HIDAPI': '0'},
        )
