from __future__ import annotations

import logging
import os
from os import environ
from typing import TYPE_CHECKING

from ... import Command
from ...batoceraPaths import CACHE, CONFIGS, SAVES, ensure_parents_and_open
from ...controller import Controller, generate_sdl_game_controller_config
from ...utils import vulkan
from ...utils.configparser import CaseSensitiveRawConfigParser
from ..Generator import Generator

if TYPE_CHECKING:
    from pathlib import Path

    from ...controller import Controllers
    from ...Emulator import Emulator
    from ...input import InputMapping
    from ...types import HotkeysContext


_logger = logging.getLogger(__name__)

_INSTALL_DIR = '/userdata/system/add-ons/azaharplus'


def azaharplus_program() -> str:
    """AzaharPlus unpacked from its AppImage by the installer (it ends as soon
    as it closes; from the AppImage it took longer than Batocera waits when a
    game is stopped), or the AppImage an older install has."""
    if os.access(f'{_INSTALL_DIR}/app/AppRun', os.X_OK):
        return f'{_INSTALL_DIR}/app/AppRun'
    return f'{_INSTALL_DIR}/azahar.AppImage'


def sdl_guid(controller: Controller) -> str:
    """The pad's GUID as AzaharPlus sees it. AzaharPlus has its own SDL built
    in, which puts a CRC16 of the pad's name in bytes 2-3 of the GUID (SDL
    2.26 and later); Batocera's GUID has 0000 there, so AzaharPlus didn't
    match it to the pad and ignored the pad in games started from ES."""
    guid = controller.guid
    if len(guid) != 32 or guid[4:8] != '0000' or guid[8:12] == '0000':
        return guid  # already has a CRC, or isn't a vendor/product GUID
    name = controller.real_name
    try:
        event = os.path.basename(controller.device_path)
        with open(f'/sys/class/input/{event}/device/name') as f:
            name = f.read().strip()  # the name SDL reads from the device
    except (OSError, TypeError):
        pass
    if not name:
        return guid
    crc = 0
    for byte in name.encode():
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return f'{guid[:4]}{crc & 0xFF:02x}{crc >> 8:02x}{guid[8:]}'

class AzaharplusGenerator(Generator):

    def getHotkeysContext(self) -> HotkeysContext:
        return {
            "name": "azaharplus",
            "keys": { "exit": ["KEY_LEFTALT", "KEY_F4"], "menu": "KEY_F4", "reset": "KEY_F6", "screen_layout": "KEY_F10", "swap_screen": "KEY_F9" }
        }

    def generate(self, system, rom, playersControllers, metadata, guns, wheels, gameResolution):
        AzaharplusGenerator.writeAZAHARConfig(CONFIGS / "azaharplus-emu" / "qt-config.ini", system, playersControllers)

        commandArray = [azaharplus_program(), rom]

        return Command.Command(array=commandArray, env={
            "XDG_CONFIG_HOME": CONFIGS,
            "XDG_DATA_HOME": SAVES / "3ds",
            "XDG_CACHE_HOME": CACHE,
            "XDG_RUNTIME_DIR": SAVES / "3ds" / "azaharplus-emu",
            "SDL_GAMECONTROLLERCONFIG": generate_sdl_game_controller_config(playersControllers),
            "SDL_JOYSTICK_HIDAPI": "0"
            }
        )

    def getMouseMode(self, config, rom):
        return config.get("azahar_screen_layout") != '1-false'

    @staticmethod
    def writeAZAHARConfig(
        azaharConfigFile: Path,
        system: Emulator,
        playersControllers: Controllers
    ) -> None:
        azaharButtons = {
            "button_a":      "a",
            "button_b":      "b",
            "button_x":      "x",
            "button_y":      "y",
            "button_up":     "up",
            "button_down":   "down",
            "button_left":   "left",
            "button_right":  "right",
            "button_l":      "pageup",
            "button_r":      "pagedown",
            "button_start":  "start",
            "button_select": "select",
            "button_zl":     "l2",
            "button_zr":     "r2",
            "button_home":   "hotkey"
        }

        azaharAxis = {
            "circle_pad":    "joystick1",
            "c_stick":       "joystick2"
        }

        azaharConfig = CaseSensitiveRawConfigParser(strict=False)
        if azaharConfigFile.exists():
            azaharConfig.read(azaharConfigFile)

        if not azaharConfig.has_section("Layout"):
            azaharConfig.add_section("Layout")
        azaharConfig.set("Layout", "custom_layout", "false")
        azaharConfig.set("Layout", r"custom_layout\default", "false")
        layout_option, swap_screen = system.config.get("azahar_screen_layout", "0-false").split('-')
        azaharConfig.set("Layout", "swap_screen",   swap_screen)
        azaharConfig.set("Layout", r"swap_screen\default", "false")
        azaharConfig.set("Layout", "layout_option", layout_option)
        azaharConfig.set("Layout", r"layout_option\default", "false")

        if not azaharConfig.has_section("System"):
            azaharConfig.add_section("System")
        azaharConfig.set("System", "is_new_3ds", system.config.get_bool("azahar_is_new_3ds", return_values=("true", "false")))
        azaharConfig.set("System", r"is_new_3ds\default", "false")
        azaharConfig.set("System", "region_value", str(getAzaharLangFromEnvironment()))
        azaharConfig.set("System", r"region_value\default", "false")

        if not azaharConfig.has_section("UI"):
            azaharConfig.add_section("UI")
        azaharConfig.set("UI", "fullscreen", "true")
        azaharConfig.set("UI", r"fullscreen\default", "false")
        azaharConfig.set("UI", "displayTitleBars", "false")
        azaharConfig.set("UI", r"displayTitleBars\default", "false")
        azaharConfig.set("UI", "firstStart", "false")
        azaharConfig.set("UI", r"firstStart\default", "false")
        azaharConfig.set("UI", "hideInactiveMouse", "true")
        azaharConfig.set("UI", r"hideInactiveMouse\default", "false")
        azaharConfig.set("UI", "enable_discord_presence", "false")
        azaharConfig.set("UI", r"enable_discord_presence\default", "false")
        azaharConfig.set("UI", "calloutFlags", "1")
        azaharConfig.set("UI", r"calloutFlags\default", "false")
        azaharConfig.set("UI", "confirmClose", "false")
        azaharConfig.set("UI", r"confirmclose\default", "false")
        azaharConfig.set("UI", r"Paths\screenshotPath", "/userdata/screenshots")
        azaharConfig.set("UI", r"Paths\screenshotPath\default", "false")
        azaharConfig.set("UI", r"Updater\check_for_update_on_start", "false")
        azaharConfig.set("UI", r"Updater\check_for_update_on_start\default", "false")

        if not azaharConfig.has_section("Renderer"):
            azaharConfig.add_section("Renderer")
        azaharConfig.set("Renderer", "use_hw_renderer", "true")
        azaharConfig.set("Renderer", r"use_hw_renderer\default", "false")
        azaharConfig.set("Renderer", "use_hw_shader", system.config.get_bool("azahar_use_hw_shader", True, return_values=("true", "false")))
        azaharConfig.set("Renderer", r"use_hw_shader\default", "false")
        azaharConfig.set("Renderer", "use_shader_jit",  "true")
        azaharConfig.set("Renderer", r"use_hw_shader_jit\default", "false")
        azaharConfig.set("Renderer", "graphics_api", system.config.get("azahar_graphics_api", "1"))
        azaharConfig.set("Renderer", r"graphics_api\default", "false")
        if system.config.get("azahar_graphics_api") == "2" and vulkan.is_available():
            _logger.debug("Vulkan driver is available on the system.")
            if vulkan.has_discrete_gpu():
                _logger.debug("A discrete GPU is available on the system. We will use that for performance")
                discrete_index = vulkan.get_discrete_gpu_index()
                if discrete_index:
                    _logger.debug("Using Discrete GPU Index: %s for Azahar", discrete_index)
                    azaharConfig.set("Renderer", "physical_device", discrete_index)
                    azaharConfig.set("Renderer", r"physical_device\default", "false")
                else:
                    _logger.debug("Couldn't get discrete GPU index")
            else:
                _logger.debug("Discrete GPU is not available on the system. Using default.")
        azaharConfig.set("Renderer", "use_vsync_new", system.config.get_bool("azahar_use_vsync_new", True, return_values=("true", "false")))
        azaharConfig.set("Renderer", r"use_vsync_new\default", "false")
        azaharConfig.set("Renderer", "resolution_factor", system.config.get("azahar_resolution_factor", "1"))
        azaharConfig.set("Renderer", r"resolution_factor\default", "false")
        azaharConfig.set("Renderer", "async_shader_compilation", system.config.get_bool("azahar_async_shader_compilation", return_values=("true", "false")))
        azaharConfig.set("Renderer", r"async_shader_compilation\default", "false")
        azaharConfig.set("Renderer", "use_frame_limit", system.config.get_bool("azahar_use_frame_limit", True, return_values=("true", "false")))
        azaharConfig.set("Renderer", r"use_frame_limit\default", "false")

        if not azaharConfig.has_section("WebService"):
            azaharConfig.add_section("WebService")
        azaharConfig.set("WebService", "enable_telemetry",  "false")
        azaharConfig.set("WebService", r"enable_telemetry\default", "false")

        if not azaharConfig.has_section("Utility"):
            azaharConfig.add_section("Utility")
        azaharConfig.set("Utility", "use_disk_shader_cache", system.config.get_bool("azahar_use_disk_shader_cache", return_values=("true", "false")))
        azaharConfig.set("Utility", r"use_disk_shader_cache\default", "false")
        match system.config.get('azahar_custom_textures'):
            case '0' | system.config.MISSING:
                azaharConfig.set("Utility", "custom_textures",  "false")
                azaharConfig.set("Utility", r"custom_textures\default", "false")
                azaharConfig.set("Utility", "preload_textures", "false")
                azaharConfig.set("Utility", r"preload_textures\default", "false")
            case _ as textures:
                tab = textures.split('-')
                azaharConfig.set("Utility", "custom_textures",  "true")
                azaharConfig.set("Utility", r"custom_textures\default", "false")
                if tab[1] == 'normal':
                    azaharConfig.set("Utility", "async_custom_loading", "true")
                    azaharConfig.set("Utility", r"async_custom_loading\default", "false")
                    azaharConfig.set("Utility", "preload_textures", "false")
                    azaharConfig.set("Utility", r"preload_textures\default", "false")
                else:
                    azaharConfig.set("Utility", "async_custom_loading", "false")
                    azaharConfig.set("Utility", r"async_custom_loading\default", "false")
                    azaharConfig.set("Utility", "preload_textures", "true")
                    azaharConfig.set("Utility", r"preload_textures\default", "false")

        if not azaharConfig.has_section("Controls"):
            azaharConfig.add_section("Controls")
        if not azaharConfig.has_option("Controls", r"profiles\size"):
            azaharConfig.set("Controls", "profile", "0")
            azaharConfig.set("Controls", r"profile\default", "false")
            azaharConfig.set("Controls", r"profiles\1\name", "default")
            azaharConfig.set("Controls", r"profiles\1\name\default", "false")
            azaharConfig.set("Controls", r"profiles\size", "1")
            azaharConfig.set("Controls", r"profiles\size\default", "false")

        if controller := Controller.find_player_number(playersControllers, 1):
            pad_guid = sdl_guid(controller)
            for x in azaharButtons:
                azaharConfig.set("Controls", f"profiles\\1\\{x}", f'"{AzaharplusGenerator.setButton(azaharButtons[x], pad_guid, controller.inputs)}"')
                azaharConfig.set("Controls", f"profiles\\1\\{x}\\default", "false")
            for x in azaharAxis:
                azaharConfig.set("Controls", f"profiles\\1\\{x}", f'"{AzaharplusGenerator.setAxis(azaharAxis[x], pad_guid, controller.inputs)}"')
                azaharConfig.set("Controls", f"profiles\\1\\{x}\\default", "false")

        with ensure_parents_and_open(azaharConfigFile, 'w') as configfile:
            azaharConfig.write(configfile)

    @staticmethod
    def setButton(key: str, padGuid: str, padInputs: InputMapping) -> str | None:
        if key in padInputs:
            input = padInputs[key]
            if input.type == "button":
                return f"api:controller,button:{input.id},engine:sdl,guid:{padGuid},port:0"
            if input.type == "hat":
                return f"direction:{AzaharplusGenerator.hatdirectionvalue(input.value)},engine:sdl,guid:{padGuid},hat:{input.id},port:0"
            if input.type == "axis":
                return f"api:controller,axis:{input.id},direction:+,engine:sdl,guid:{padGuid},port:0,threshold:0.500000"
        return None

    @staticmethod
    def setAxis(key: str, padGuid: str, padInputs: InputMapping) -> str:
        inputx = None
        inputy = None
        if key == "joystick1" and "joystick1left" in padInputs:
            inputx = padInputs["joystick1left"]
        elif key == "joystick2" and "joystick2left" in padInputs:
            inputx = padInputs["joystick2left"]
        if key == "joystick1" and "joystick1up" in padInputs:
            inputy = padInputs["joystick1up"]
        elif key == "joystick2" and "joystick2up" in padInputs:
            inputy = padInputs["joystick2up"]
        if inputx is None or inputy is None:
            return ""
        return f"api:controller,axis_x:{inputx.id},axis_y:{inputy.id},deadzone:0.000000,engine:sdl,guid:{padGuid},port:0"

    @staticmethod
    def hatdirectionvalue(value: str) -> str:
        if int(value) == 1:
            return "up"
        if int(value) == 4:
            return "down"
        if int(value) == 2:
            return "right"
        if int(value) == 8:
            return "left"
        return "unknown"


def getAzaharLangFromEnvironment():
    region = { "AUTO": -1, "JPN": 0, "USA": 1, "EUR": 2, "AUS": 3, "CHN": 4, "KOR": 5, "TWN": 6 }
    availableLanguages = {
        "ja_JP": "JPN",
        "en_US": "USA",
        "de_DE": "EUR",
        "es_ES": "EUR",
        "fr_FR": "EUR",
        "it_IT": "EUR",
        "hu_HU": "EUR",
        "pt_PT": "EUR",
        "ru_RU": "EUR",
        "en_AU": "AUS",
        "zh_CN": "CHN",
        "ko_KR": "KOR",
        "zh_TW": "TWN"
    }
    lang = environ['LANG'][:5]
    if lang in availableLanguages:
        return region[availableLanguages[lang]]
    return region["AUTO"]
