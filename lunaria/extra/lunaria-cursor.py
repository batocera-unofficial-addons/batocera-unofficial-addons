#!/usr/bin/env python3
"""Give Lunaria's window a large mouse pointer, for playing on a TV.

Lunaria does not set a pointer of its own, so its window shows the small
desktop arrow, which is hard to see from a couch. This waits for the window
of the given process and sets a big Adwaita arrow on it. The pointer belongs
to that window only, so EmulationStation and other apps are not changed.

Usage: lunaria-cursor.py <pid> [size]
"""

import ctypes
import subprocess
import sys
import time

pid = sys.argv[1]
size = int(sys.argv[2]) if len(sys.argv) > 2 else 64


def lunaria_windows():
    """Lunaria's X windows (it can show a loading window first)."""
    result = subprocess.run(['xdotool', 'search', '--pid', pid],
                            capture_output=True, text=True)
    return [int(w) for w in result.stdout.split()]


x11 = ctypes.cdll.LoadLibrary('libX11.so.6')
xcursor = ctypes.cdll.LoadLibrary('libXcursor.so.1')
x11.XOpenDisplay.restype = ctypes.c_void_p
x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
x11.XDefineCursor.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
x11.XFlush.argtypes = [ctypes.c_void_p]
x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
xcursor.XcursorSetTheme.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
xcursor.XcursorSetDefaultSize.argtypes = [ctypes.c_void_p, ctypes.c_int]
xcursor.XcursorLibraryLoadCursor.restype = ctypes.c_ulong
xcursor.XcursorLibraryLoadCursor.argtypes = [ctypes.c_void_p, ctypes.c_char_p]

display = x11.XOpenDisplay(None)
if not display:
    sys.exit("lunaria-cursor: cannot open the display")
xcursor.XcursorSetTheme(display, b'Adwaita')
xcursor.XcursorSetDefaultSize(display, size)
cursor = xcursor.XcursorLibraryLoadCursor(display, b'left_ptr')
if not cursor:
    sys.exit("lunaria-cursor: the Adwaita pointer was not found")

# Set it on every Lunaria window as it appears, for as long as Lunaria runs
# (up to the first two minutes, which covers the loading window and the game)
done = set()
for _ in range(240):
    if subprocess.run(['kill', '-0', pid], capture_output=True).returncode != 0:
        break
    for window in lunaria_windows():
        if window not in done:
            x11.XDefineCursor(display, window, cursor)
            done.add(window)
    x11.XFlush(display)
    time.sleep(0.5)

# The window keeps the pointer after this connection closes
x11.XCloseDisplay(display)
