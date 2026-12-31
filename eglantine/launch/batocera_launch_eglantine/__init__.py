from __future__ import annotations

import importlib.util

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator, HotkeysContext

# batocera-launch emulators for the Switch 2 emulators (Batocera 44 and later,
# which have no configgen). The installer registers them as the "eglantine"
# and "lichii" entry points. Before the game starts, they write the emulator's
# settings from what Batocera resolved (the options chosen in ES,
# the players' controllers) with the add-on's eglantine_config.py, shared
# with the configgen generators of Batocera 43 and earlier, which also gives
# the command: the game, or the emulator's own window for the rom "config"
# (F1 > Applications runs batocera-launch -rom config, as Batocera's own F1
# entries do).
_ADDON = '/userdata/system/add-ons/eglantine'


def _switch2_config():
    spec = importlib.util.spec_from_file_location('eglantine_config', f'{_ADDON}/eglantine_config.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@cached_dataclass
class Eglantine(Emulator):
    switch2_emulator = 'eglantine'

    @cached_property
    def hotkeygen_context(self) -> HotkeysContext:
        return {
            'name': self.switch2_emulator,
            'keys': {'exit': ['KEY_LEFTALT', 'KEY_F4']},
        }

    async def configure(self) -> Command:
        command, env = _switch2_config().configure(self.switch2_emulator, self.config, self.controllers, self.rom)
        return Command(command, env=env)


@cached_dataclass
class Lichii(Eglantine):
    switch2_emulator = 'lichii'

