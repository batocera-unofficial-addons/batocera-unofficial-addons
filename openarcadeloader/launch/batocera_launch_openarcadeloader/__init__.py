from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from batocera_common.dataclasses import cached_dataclass, cached_property
from batocera_launch import Command, Emulator

from . import common

if TYPE_CHECKING:
    from batocera_launch import HotkeysContext


# batocera-launch emulator for Open Arcade Loader (Batocera 44 and later).
# openarcadeloader.sh registers it as the "openarcadeloader" entry point.
@cached_dataclass
class OpenArcadeLoader(Emulator):

    @cached_property
    def hotkeygen_context(self) -> HotkeysContext:
        return common.HOTKEYS

    @property
    def execution_path(self) -> Path:
        return common.APP_DIR

    # Games write in their own folder: a .squashfs gets a writable layer, kept
    # in /userdata/saves/<system>/<game>
    def needs_overlayfs(self, rom: Path, /) -> bool:
        return True

    # The loader draws the bezels and gun borders: each game has its own shape
    @property
    def handles_bezels(self) -> bool:
        return True

    @cached_property
    def in_game_ratio(self) -> float:
        return 16 / 9

    async def configure(self) -> Command:
        if str(self.config.rom) == 'config':
            from batocera_launch.devices.controller import Controller, generate_sdl_game_controller_config
            from batocera_launch.devices.input import Input
            from batocera_launch.paths import SYSTEM_ES_DIR, USER_ES_DIR

            command = common.gui_command()
            pads = self.controllers or common.es_pads(Controller, Input, (USER_ES_DIR, SYSTEM_ES_DIR))
            sdl_config = generate_sdl_game_controller_config(pads)
        else:
            command = common.game_command(
                self.config.get, self.system, self.config.rom.stem, self.rom, self.guns)
            sdl_config = self.get_sdl_game_controller_config()
        return Command(command, env=common.environment(self.controllers, sdl_config))
