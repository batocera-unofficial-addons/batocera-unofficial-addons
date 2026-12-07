from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator

if TYPE_CHECKING:
    from batocera_launch import HotkeysContext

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


def game_path(rom: Path) -> Path:
    """A disc image, or a folder with default.xbe (a .squashfs game is a folder)."""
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
                'exit': _EXIT,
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
