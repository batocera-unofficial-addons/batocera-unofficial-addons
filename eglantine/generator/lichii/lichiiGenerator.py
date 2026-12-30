from __future__ import annotations

from ..eglantine.eglantineGenerator import Switch2Generator


# configgen generator for Lichii: the Switch 2 add-on's shared generator
# (eglantine/eglantineGenerator.py) with Lichii as the emulator
class LichiiGenerator(Switch2Generator):
    switch2_emulator = 'lichii'
