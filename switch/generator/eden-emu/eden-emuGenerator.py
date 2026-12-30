from __future__ import annotations

import importlib.util
from typing import TYPE_CHECKING

from ... import Command
from ..Generator import Generator

if TYPE_CHECKING:
    from ...types import HotkeysContext

# configgen generators for the Switch emulators (Batocera 43 and earlier; 44
# uses the batocera-launch emulators in batocera_launch_switch). BUA's Python
# hook adds this folder to configgen's generators.
#
# emulatorlauncher finds the generator of emulator "eden-emu" as module
# eden-emu.eden-emuGenerator, class Eden-emuGenerator. The names keep the
# hyphen of the emulator names ES shows (an older Switch pack's, so each game's
# chosen emulator carries over), so the class is registered under that name
# below. Plain "ryujinx" and "citron" are Batocera's own generators.
#
# The add-on's switch_config.py writes the emulator's settings from what
# Batocera resolved (options chosen in ES, the players' controllers) and gives
# the command: the game, or the emulator's own window for the rom "config"
# (F1 > Applications runs emulatorlauncher -rom config, as Batocera's own F1
# entries do).
_ADDON = '/userdata/system/add-ons/switch'


def switch_config():
    spec = importlib.util.spec_from_file_location('switch_config', f'{_ADDON}/switch_config.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SwitchGenerator(Generator):
    es_name = 'eden-emu'

    def getHotkeysContext(self) -> HotkeysContext:
        return {
            "name": self.es_name,
            "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"]},
        }

    def generate(self, system, rom, playersControllers, metadata, guns, wheels, gameResolution):
        command, env = switch_config().configure(self.es_name, system.config, playersControllers, rom)
        return Command.Command(array=command, env=env)


class EdenGenerator(SwitchGenerator):
    es_name = 'eden-emu'


globals()['Eden-emuGenerator'] = EdenGenerator
