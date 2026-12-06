from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator

if TYPE_CHECKING:
    from batocera_launch import HotkeysContext

_APPIMAGE = '/userdata/system/add-ons/xbased/xbased.AppImage'
_IMAGES = ('.iso', '.xiso', '.chd')


def game_path(rom: Path) -> Path:
    """A disc image, or a folder with default.xbe (a .squashfs game is a folder)."""
    if rom.is_dir() and not (rom / 'default.xbe').exists():
        for ext in _IMAGES:
            found = sorted(rom.rglob(f'*{ext}'))
            if found:
                return found[0]
    return rom


def options(config) -> list[str]:
    """Full screen, plus each batocera.conf key xbased_<option> (the ES options
    in es_features_xbased.cfg, or set by hand) as xbased's <option>=<value>."""
    opts = ['fullscreen=1']
    for key in sorted(config):
        if isinstance(key, str) and key.startswith('xbased_') and len(key) > 7:
            value = str(config.get(key) or '').strip()
            if value:
                opts.append(f'{key[7:]}={value}')
    return opts


# batocera-launch emulator for xbased (Batocera 44 and later).
# xbased.sh registers it as the "xbased" entry point. xbased keeps its
# settings, saves and states in XDG_DATA_HOME/xbased, so
# /userdata/system/configs/xbased.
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

    async def configure(self) -> Command:
        return Command(
            [_APPIMAGE, str(game_path(Path(self.rom))), *options(self.config)],
            env={'XDG_DATA_HOME': '/userdata/system/configs'},
        )
