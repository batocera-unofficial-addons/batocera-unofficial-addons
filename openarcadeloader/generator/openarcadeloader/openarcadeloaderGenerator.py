from __future__ import annotations

import os
from pathlib import Path

from ... import Command
from ...batoceraPaths import BATOCERA_ES_DIR, USER_ES_DIR
from ...controller import Controller, generate_sdl_game_controller_config
from ...input import Input
from ..Generator import Generator
from . import common


# configgen generator for Open Arcade Loader (Batocera 43 and earlier; 44 and
# later use the batocera-launch emulator in launch/). BUA's usercustomize.py
# hook adds add-ons/*/generator to configgen.generators.
class OpenarcadeloaderGenerator(Generator):

    def getHotkeysContext(self):
        return common.HOTKEYS

    # Games write in their own folder: a .squashfs gets a writable layer, kept
    # in /userdata/saves/<system>/<game>
    def writesToRom(self, config) -> bool:
        return True

    # The loader draws the bezels and gun borders: each game has its own shape
    def supportsInternalBezels(self) -> bool:
        return True

    def getInGameRatio(self, config, gameResolution, rom):
        return 16 / 9

    def generate(self, system, rom, playersControllers, metadata, guns, wheels, gameResolution):
        os.chdir(common.APP_DIR)
        controllers = list(playersControllers or [])
        if str(rom) == 'config':
            command = common.gui_command()
            pads = controllers or common.es_pads(Controller, Input, (USER_ES_DIR, BATOCERA_ES_DIR))
        else:
            rom, get = Path(rom), system.config.get
            name = rom.name if rom.is_dir() else rom.stem
            command = common.game_command(get, system.name, name, rom, guns)
            pads = controllers
        return Command.Command(
            array=command,
            env=common.environment(controllers, generate_sdl_game_controller_config(pads)),
        )
