from __future__ import annotations

import importlib.util
from typing import TYPE_CHECKING

from ... import Command
from ..Generator import Generator

if TYPE_CHECKING:
    from ...types import HotkeysContext

# configgen generator for Emuendo (Batocera 43 and earlier; 44 uses the batocera-launch emulator in
# batocera_launch_emuendo). BUA's Python hook adds this folder to configgen's generators.
# emulatorlauncher finds the generator of emulator "Emuendo" as module Emuendo.EmuendoGenerator, class
# EmuendoGenerator.
#
# emuendo_launch.py writes Emuendo's Ryujinx settings (with the Switch add-on's switch_config.py) and
# gives the command, which keeps the server line and the local NAT helper in place while the game runs.
_ADDON = '/userdata/system/add-ons/emuendo'


def emuendo_launch():
    spec = importlib.util.spec_from_file_location('emuendo_launch', f'{_ADDON}/emuendo_launch.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EmuendoGenerator(Generator):

    def getHotkeysContext(self) -> HotkeysContext:
        return {
            "name": "emuendo",
            "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"]},
        }

    def generate(self, system, rom, playersControllers, metadata, guns, wheels, gameResolution):
        command, env = emuendo_launch().configure(system.config, playersControllers, rom)
        return Command.Command(array=command, env=env)
