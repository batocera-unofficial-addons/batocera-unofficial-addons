import importlib.util

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator, HotkeysContext

# batocera-launch emulator for Emuendo (Batocera 44 and later, which have no configgen). The installer
# registers it as the "Emuendo" entry point, the emulator name in es_systems_switch.cfg.
# emuendo_launch.py writes Emuendo's Ryujinx settings (with the Switch add-on's switch_config.py) and
# gives the command, which keeps the server line and the local NAT helper in place while the game runs.
_ADDON = '/userdata/system/add-ons/emuendo'


def _emuendo_launch():
    spec = importlib.util.spec_from_file_location('emuendo_launch', f'{_ADDON}/emuendo_launch.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@cached_dataclass
class Emuendo(Emulator):

    @cached_property
    def hotkeygen_context(self) -> HotkeysContext:
        return {
            'name': 'emuendo',
            'keys': {'exit': ['KEY_LEFTALT', 'KEY_F4']},
        }

    async def configure(self) -> Command:
        command, env = _emuendo_launch().configure(self.config, self.controllers, self.rom)
        return Command(command, env=env)
