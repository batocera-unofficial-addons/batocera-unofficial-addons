from __future__ import annotations

from typing import TYPE_CHECKING

from ... import Command
from ..Generator import Generator

if TYPE_CHECKING:
    from ...types import HotkeysContext


class LunariaGenerator(Generator):

    def getHotkeysContext(self) -> HotkeysContext:
        return {
            "name": "lunaria",
            "keys": { "exit": ["KEY_LEFTALT", "KEY_F4"] }
        }

    def generate(self, system, rom, playersControllers, metadata, guns, wheels, gameResolution):
        # lunaria-launch.sh runs the game full screen and logs to
        # /userdata/system/logs/lunaria.log
        commandArray = ['/userdata/system/add-ons/lunaria/lunaria-launch.sh', str(rom)]

        return Command.Command(array=commandArray, env={})
