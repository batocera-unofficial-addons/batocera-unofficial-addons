import importlib.util

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator, HotkeysContext

# batocera-launch emulators for the Switch emulators (Batocera 44 and later,
# which have no configgen). The installer registers each as an entry point under
# its name in ES ("eden-emu", "ryujinx-emu", ...). Before the game starts, they
# write the emulator's settings from what Batocera resolved (options chosen in ES, the players'
# controllers) with the add-on's switch_config.py, shared with the configgen
# generators of Batocera 43 and earlier, which also gives the command: the
# game, or the emulator's own window for the rom "config" (F1 > Applications
# runs batocera-launch -rom config, as Batocera's own F1 entries do).
_ADDON = '/userdata/system/add-ons/switch'


def _switch_config():
    spec = importlib.util.spec_from_file_location('switch_config', f'{_ADDON}/switch_config.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@cached_dataclass
class Eden(Emulator):
    es_name = 'eden-emu'

    @cached_property
    def hotkeygen_context(self) -> HotkeysContext:
        return {
            'name': self.es_name,
            'keys': {'exit': ['KEY_LEFTALT', 'KEY_F4']},
        }

    async def configure(self) -> Command:
        command, env = _switch_config().configure(self.es_name, self.config, self.controllers, self.rom)
        return Command(command, env=env)


@cached_dataclass
class Ryujinx(Eden):
    es_name = 'ryujinx-emu'


@cached_dataclass
class EdenNightly(Eden):
    es_name = 'eden-nightly-emu'


@cached_dataclass
class Citron(Eden):
    es_name = 'citron-emu'


@cached_dataclass
class Suyu(Eden):
    es_name = 'suyu-emu'


@cached_dataclass
class RyujinxCanary(Eden):
    es_name = 'ryujinx-canary-emu'


@cached_dataclass
class KenjiNx(Eden):
    es_name = 'kenjinx-emu'
