"""Stand-in pygame for headless tests: every attribute is a MagicMock."""
import sys, types
from unittest import mock
class _Mod(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith('__'): raise AttributeError(name)
        m = mock.MagicMock(name='pygame.'+name); setattr(self, name, m); return m
mod = _Mod('pygame')
for const in ['K_RETURN','K_KP_ENTER','K_ESCAPE','K_UP','K_DOWN','K_LEFT','K_RIGHT','K_SPACE','K_x','K_a','K_b','KEYDOWN','QUIT','JOYBUTTONDOWN','JOYHATMOTION','JOYAXISMOTION','JOYDEVICEADDED','JOYDEVICEREMOVED','MOUSEBUTTONDOWN','SRCALPHA','FULLSCREEN','NOFRAME']:
    setattr(mod, const, hash(const) % 10000)
class Surface(mock.MagicMock): pass
class Rect(mock.MagicMock): pass
mod.Surface = Surface; mod.Rect = Rect
sys.modules['pygame'] = mod
_screen = mock.MagicMock(name='screen'); _screen.get_size.return_value = (1280, 720)
_screen.get_width.return_value = 1280; _screen.get_height.return_value = 720
mod.display.set_mode.return_value = _screen
mod.display.get_surface.return_value = _screen
_info = mock.MagicMock(); _info.current_w = 1280; _info.current_h = 720
mod.display.Info.return_value = _info
mod.display.get_desktop_sizes.return_value = [(1280, 720)]
mod.joystick.get_count.return_value = 0
mod.time.get_ticks.return_value = 0
_font = mock.MagicMock(); _font.get_height.return_value = 20; _font.size.return_value = (10, 20)
_font.render.return_value.get_width.return_value = 10; _font.render.return_value.get_height.return_value = 20
_font.render.return_value.get_size.return_value = (10, 20)
mod.font.Font.return_value = _font; mod.font.SysFont.return_value = _font
