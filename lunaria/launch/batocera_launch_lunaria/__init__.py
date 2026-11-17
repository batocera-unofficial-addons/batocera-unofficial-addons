from __future__ import annotations

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator, HotkeysContext


# batocera-launch emulator for Lunaria (Batocera 44 and later, which have no
# configgen). The installer registers it as the "lunaria" entry point.
@cached_dataclass
class Lunaria(Emulator):

    @cached_property
    def hotkeygen_context(self) -> HotkeysContext:
        return {
            'name': 'lunaria',
            'keys': {'exit': ['KEY_LEFTALT', 'KEY_F4']},
        }

    async def configure(self) -> Command:
        # lunaria-launch.sh runs the game full screen and logs to
        # /userdata/system/logs/lunaria.log
        return Command(['/userdata/system/add-ons/lunaria/lunaria-launch.sh', self.rom])
