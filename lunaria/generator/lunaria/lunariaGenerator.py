from __future__ import annotations

from typing import TYPE_CHECKING

from ... import Command
from ...controller import generate_sdl_game_controller_config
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

        # Lunaria hands the pad to the game as an Android controller; the
        # mappings of the pads configured in EmulationStation tell it which
        # button is which.
        return Command.Command(array=commandArray, env={
            "SDL_GAMECONTROLLERCONFIG": generate_sdl_game_controller_config(playersControllers),
            # The game's resolution: lunaria-launch.sh starts the Android
            # screen at it unless lunaria.conf sets a size.
            "BATOCERA_GAME_WIDTH": str(gameResolution["width"]),
            "BATOCERA_GAME_HEIGHT": str(gameResolution["height"]),
        })
