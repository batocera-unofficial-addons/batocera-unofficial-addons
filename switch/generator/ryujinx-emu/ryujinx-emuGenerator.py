from __future__ import annotations

import importlib

# configgen generator for Ryujinx: the Switch add-on's shared generator
# (eden-emu/eden-emuGenerator.py) with Ryujinx as the emulator. Registered as
# Ryujinx-emuGenerator, the class emulatorlauncher looks for (see there).
_shared = importlib.import_module(__package__.rsplit('.', 1)[0] + '.eden-emu.eden-emuGenerator')


class RyujinxGenerator(_shared.SwitchGenerator):
    es_name = 'ryujinx-emu'


globals()['Ryujinx-emuGenerator'] = RyujinxGenerator
