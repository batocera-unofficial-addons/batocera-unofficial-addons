from __future__ import annotations

import importlib

# configgen generator for every Switch emulator but Eden: the add-on's shared
# generator (eden-emu/eden-emuGenerator.py) with another emulator. The
# installer copies this file to <name>/<name>Generator.py for each of them
# (ryujinx-emu, citron-emu, ...), and the folder's name says which one it is.
# Registered as the class emulatorlauncher looks for (see eden-emuGenerator.py).
_generators, _name = __package__.rsplit('.', 1)
_shared = importlib.import_module(_generators + '.eden-emu.eden-emuGenerator')

globals()[f'{_name.capitalize()}Generator'] = type(
    'OtherGenerator', (_shared.SwitchGenerator,), {'es_name': _name})
