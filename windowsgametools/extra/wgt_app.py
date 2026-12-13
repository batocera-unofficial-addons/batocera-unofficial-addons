#!/usr/bin/env python3
"""Windows Game Tools: the screens.

Drawn like the BUA app (same palette, tiles, chips and button bar, and the
BUA theme you picked), and driven with a controller or the keyboard.

  WGT_WINDOWED=1      a 1280x720 window instead of full screen
  WGT_ROOT=<folder>   every /userdata path under that folder (testing)
  WGT_SHOT=<file>     draw a screen to a PNG and exit (testing); WGT_KEYS=down,accept,...
                      presses buttons first, WGT_PAD=xbox|playstation|nintendo picks the glyphs
"""
from __future__ import annotations

import colorsys
import math
import os
import queue
import sys
import threading
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wgt_core as core  # noqa: E402

APP = "Windows Game Tools"

# ------------------------------------------------------------------ palette (BUA's)

BG = (10, 13, 18)
CARD = (27, 35, 45)
CARD_HI = (36, 48, 62)
ACCENT = (58, 166, 255)
FG = (236, 242, 248)
MUTED = (139, 152, 166)
SELECT = (58, 166, 255)
SUCCESS = (76, 205, 140)
WARN = (240, 176, 64)
DANGER = (235, 87, 87)
FOOTER_BG = (6, 8, 12)
BG_TOP = (16, 22, 32)
PANEL_DARK = (17, 23, 31)
LINE = (34, 45, 58)
DIALOG_FILL = (24, 31, 41)
DIALOG_BORDER = (48, 62, 80)
TRACK = (44, 58, 74)
FIELD = (14, 19, 26)
ICON_IDLE = (172, 184, 198)
CHIP_FG = (205, 230, 255)
CHIP_BG = (26, 70, 120)
TEXT_SOFT = (196, 206, 218)
TEXT_FAINT = (92, 108, 126)
ON_ACCENT = FG

_NEUTRALS = ("BG", "CARD", "CARD_HI", "FG", "MUTED", "FOOTER_BG", "BG_TOP", "PANEL_DARK", "LINE",
             "DIALOG_FILL", "DIALOG_BORDER", "TRACK", "FIELD", "ICON_IDLE", "CHIP_FG", "CHIP_BG",
             "TEXT_SOFT", "TEXT_FAINT")
_BLUE = {k: globals()[k] for k in _NEUTRALS}
THEME_FILE = "/userdata/system/add-ons/bua_theme.txt"
THEMES = {
    "blue": (58, 166, 255), "green": (46, 204, 113), "red": (235, 77, 75),
    "orange": (255, 140, 40), "pink": (255, 92, 170), "purple": (155, 100, 255),
    "yellow": (250, 204, 50), "gray": (150, 158, 168), "white": (240, 242, 246),
}


def _lum(rgb) -> float:
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def apply_theme(name: str) -> None:
    """The same theme logic as the BUA app, so both look alike."""
    global ACCENT, SELECT, ON_ACCENT
    name = name if name in THEMES else "blue"
    accent = THEMES[name]
    if name == "blue":
        neutrals = dict(_BLUE)
    else:
        hue = colorsys.rgb_to_hsv(*(c / 255 for c in accent))[0]
        sat = 0.0 if name in ("gray", "white") else 1.0

        def tint(rgb):
            _h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue, s * sat, v))
        neutrals = {k: tint(v) for k, v in _BLUE.items()}
    globals().update(neutrals)
    ACCENT = accent
    if _lum(accent) > 0.4:
        ON_ACCENT = neutrals["BG"]
        SELECT = tuple(round(a * 0.45 + b * 0.55) for a, b in zip(accent, neutrals["BG"]))
    else:
        ON_ACCENT, SELECT = neutrals["FG"], accent


def load_theme() -> None:
    try:
        with open(core.P(THEME_FILE)) as f:
            apply_theme(f.read().strip())
    except OSError:
        apply_theme("blue")


# ------------------------------------------------------------------ display and drawing

screen: pygame.Surface = None  # type: ignore
W = H = 0
SCALE = 1.0
FONTS: dict = {}
BACKGROUND = None


def S(n: float) -> int:
    return int(round(n * SCALE))


def init_display() -> None:
    global screen, W, H, SCALE, FONTS, BACKGROUND
    if os.environ.get("WGT_WINDOWED") or os.environ.get("WGT_SHOT"):
        screen = pygame.display.set_mode((1280, 720) if not os.environ.get("WGT_SIZE") else
                                         tuple(int(x) for x in os.environ["WGT_SIZE"].split("x")))
    else:
        info = pygame.display.Info()
        screen = pygame.display.set_mode((info.current_w, info.current_h))
    pygame.display.set_caption(APP)
    pygame.mouse.set_visible(False)
    W, H = screen.get_size()
    SCALE = max(1.0, min(W / 1280, H / 720))

    def font(size, bold=False):
        return pygame.font.SysFont("DejaVu Sans", S(size), bold=bold)
    FONTS = {"hero": font(30, True), "title": font(22, True), "tile": font(20, True),
             "body": font(17), "small": font(14), "big": font(44, True), "key": font(13, True)}
    BACKGROUND = None


def draw_background() -> None:
    """BUA's background: a dark gradient with a soft accent glow at the top left."""
    global BACKGROUND
    if BACKGROUND is None or BACKGROUND.get_size() != (W, H):
        surf = pygame.Surface((W, H)).convert()
        for i in range(H):
            f = i / max(1, H - 1)
            pygame.draw.line(surf, tuple(int(BG_TOP[c] + (BG[c] - BG_TOP[c]) * f) for c in range(3)), (0, i), (W, i))
        glow = pygame.Surface((64, 36), pygame.SRCALPHA)
        for r in range(28, 0, -1):
            pygame.draw.circle(glow, (*ACCENT, int(5 * (28 - r) / 28) + 1), (8, 4), r)
        surf.blit(pygame.transform.smoothscale(glow, (W, H)), (0, 0))
        BACKGROUND = surf
    screen.blit(BACKGROUND, (0, 0))


def text(s, font, color, pos, surf=None) -> pygame.Rect:
    img = FONTS[font].render(s, True, color)
    return (surf or screen).blit(img, pos)


def fit(s: str, font: str, width: int) -> str:
    f = FONTS[font]
    if f.size(s)[0] <= width:
        return s
    while s and f.size(s + "…")[0] > width:
        s = s[:-1]
    return s + "…"


def wrap(s: str, font: str, width: int) -> list[str]:
    f = FONTS[font]
    lines = []
    for para in s.split("\n"):
        line = ""
        for word in para.split(" "):
            test = (line + " " + word).strip()
            if f.size(test)[0] <= width or not line:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def draw_wrapped(s, font, color, x, y, width, gap=4) -> int:
    for line in wrap(s, font, width):
        text(line, font, color, (x, y))
        y += FONTS[font].get_height() + S(gap)
    return y


def tile(rect, selected=False, radius=None, fill=None, accent=None) -> None:
    radius = S(14) if radius is None else radius
    shadow = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 0, 0, 110), shadow.get_rect(), border_radius=radius)
    screen.blit(shadow, rect.move(0, S(5)))
    pygame.draw.rect(screen, fill or (CARD_HI if selected else CARD), rect, border_radius=radius)
    if selected:
        pygame.draw.rect(screen, accent or ACCENT, rect, width=max(2, S(3)), border_radius=radius)


def chip(s, pos, fg=None, bg=None, font="small", right=False) -> pygame.Rect:
    img = FONTS[font].render(s, True, fg or CHIP_FG)
    rect = pygame.Rect(0, 0, img.get_width() + S(20), img.get_height() + S(8))
    if right:
        rect.topright = pos
    else:
        rect.topleft = pos
    pygame.draw.rect(screen, bg or CHIP_BG, rect, border_radius=rect.h // 2)
    screen.blit(img, (rect.x + S(10), rect.y + S(4)))
    return rect


def badge(center, r, fill, kind="check") -> None:
    pygame.draw.circle(screen, fill, center, r)
    cx, cy = center
    w = max(2, r // 4)
    ink = ON_ACCENT if tuple(fill) == tuple(ACCENT) and _lum(ACCENT) > 0.4 else (255, 255, 255)
    if kind == "check":
        pts = [(cx - r * 0.45, cy), (cx - r * 0.1, cy + r * 0.35), (cx + r * 0.5, cy - r * 0.35)]
        pygame.draw.lines(screen, ink, False, [(int(x), int(y)) for x, y in pts], w)
    elif kind == "cross":
        a = int(r * 0.4)
        pygame.draw.line(screen, ink, (cx - a, cy - a), (cx + a, cy + a), w)
        pygame.draw.line(screen, ink, (cx + a, cy - a), (cx - a, cy + a), w)
    elif kind == "bang":
        pygame.draw.line(screen, ink, (cx, cy - r * 0.45), (cx, cy + r * 0.1), w)
        pygame.draw.circle(screen, ink, (cx, int(cy + r * 0.42)), max(1, w // 2 + 1))


def empty_box(center, r, color) -> None:
    pygame.draw.circle(screen, color, center, r, max(2, r // 6))


def spinner(center, r, color) -> None:
    rect = pygame.Rect(0, 0, 2 * r, 2 * r)
    rect.center = center
    a = (pygame.time.get_ticks() / 1000.0) * 6.0
    pygame.draw.arc(screen, color, rect, a, a + 4.2, max(2, r // 4))


def progress_bar(rect, frac) -> None:
    pygame.draw.rect(screen, TRACK, rect, border_radius=rect.h // 2)
    if frac is None:  # unknown: a sliding segment
        t = (pygame.time.get_ticks() / 1200.0) % 1.0
        seg = rect.w // 4
        x = rect.x + int((rect.w + seg) * t) - seg
        part = pygame.Rect(max(rect.x, x), rect.y, min(seg, rect.right - x, x + seg - rect.x), rect.h)
        if part.w > 0:
            pygame.draw.rect(screen, ACCENT, part, border_radius=rect.h // 2)
    elif frac > 0:
        pygame.draw.rect(screen, ACCENT, (rect.x, rect.y, max(rect.h, int(rect.w * frac)), rect.h),
                         border_radius=rect.h // 2)


# ------------------------------------------------------------------ icons (line art, drawn 4x and scaled down)

_ICONS: dict = {}


def icon(kind, center, size, color) -> None:
    key = (kind, int(size), tuple(color))
    img = _ICONS.get(key)
    if img is None:
        k = 4
        big = int(size * 1.5) * k
        canvas = pygame.Surface((big, big), pygame.SRCALPHA)
        _icon_shape(canvas, kind, (big // 2, big // 2), int(size) * k, color)
        img = pygame.transform.smoothscale(canvas, (big // k, big // k))
        _ICONS[key] = img
    screen.blit(img, img.get_rect(center=(int(center[0]), int(center[1]))))


def _line(s, c, a, b, w):
    pygame.draw.line(s, c, a, b, max(1, int(w)))
    for p in (a, b):
        pygame.draw.circle(s, c, p, w / 2)


def _poly(s, c, pts, w, closed=False):
    seq = list(pts) + [pts[0]] if closed else list(pts)
    for a, b in zip(seq, seq[1:]):
        _line(s, c, a, b, w)


def _arc(s, c, center, r, d0, d1, w):
    cx, cy = center
    steps = max(12, int(abs(d1 - d0) / 4))
    outer, inner = [], []
    for k in range(steps + 1):
        a = math.radians(d0 + (d1 - d0) * k / steps)
        outer.append((cx + (r + w / 2) * math.cos(a), cy - (r + w / 2) * math.sin(a)))
        inner.append((cx + (r - w / 2) * math.cos(a), cy - (r - w / 2) * math.sin(a)))
    pygame.draw.polygon(s, c, outer + inner[::-1])


def _icon_shape(s, kind, center, size, color):
    cx, cy = center
    lw = size * 0.08

    def P(x, y):
        return (cx + x * size, cy + y * size)

    if kind == "windows":  # four panes
        g = size * 0.05
        for sx in (-1, 1):
            for sy in (-1, 1):
                x0 = cx + (g if sx > 0 else -size * 0.4)
                y0 = cy + (g if sy > 0 else -size * 0.4)
                pygame.draw.rect(s, color, (x0, y0, size * 0.4 - g, size * 0.4 - g), border_radius=int(size * 0.04))
    elif kind == "games":  # a gamepad
        body = pygame.Rect(0, 0, size * 0.86, size * 0.5)
        body.center = (cx, cy)
        pygame.draw.rect(s, color, body, int(lw), border_radius=int(size * 0.25))
        _line(s, color, P(-0.26, 0), P(-0.1, 0), lw)
        _line(s, color, P(-0.18, -0.08), P(-0.18, 0.08), lw)
        pygame.draw.circle(s, color, P(0.14, 0.04), lw * 0.8)
        pygame.draw.circle(s, color, P(0.24, -0.06), lw * 0.8)
    elif kind == "runtime":  # a package
        top = [P(0, -0.42), P(0.38, -0.22), P(0, -0.02), P(-0.38, -0.22)]
        _poly(s, color, top, lw, closed=True)
        _poly(s, color, [P(-0.38, -0.22), P(-0.38, 0.22), P(0, 0.42), P(0.38, 0.22), P(0.38, -0.22)], lw)
        _line(s, color, P(0, -0.02), P(0, 0.42), lw)
    elif kind == "backup":  # a clock arrow around a box
        _arc(s, color, (cx, cy), size * 0.36, 100, 400, lw)
        _poly(s, color, [P(-0.2, -0.42), P(-0.06, -0.34), P(-0.2, -0.24)], lw)
        _poly(s, color, [P(0, -0.14), P(0, 0.02), P(0.12, 0.1)], lw)
    elif kind == "help":
        _arc(s, color, (cx, cy), size * 0.4, 0, 360, lw)
        _arc(s, color, (cx, cy - size * 0.1), size * 0.13, -60, 180, lw)
        _line(s, color, P(0.065, -0.0), P(0, 0.08), lw)
        pygame.draw.circle(s, color, P(0, 0.22), lw * 0.7)
    elif kind == "folder":
        _poly(s, color, [P(-0.42, -0.26), P(-0.14, -0.26), P(-0.06, -0.16), P(0.42, -0.16),
                         P(0.42, 0.3), P(-0.42, 0.3)], lw, closed=True)
    elif kind == "archive":  # a zipped box
        r = pygame.Rect(0, 0, size * 0.7, size * 0.8)
        r.center = (cx, cy)
        pygame.draw.rect(s, color, r, int(lw), border_radius=int(size * 0.06))
        for k in range(4):
            y = cy - size * 0.32 + k * size * 0.12
            _line(s, color, (cx - size * 0.05 + (k % 2) * size * 0.1, y), (cx + (k % 2) * size * 0.1, y), lw * 0.8)
    elif kind == "compress":  # arrows pushing in
        _poly(s, color, [P(-0.4, -0.4), P(-0.08, -0.08)], lw)
        _poly(s, color, [P(-0.26, -0.08), P(-0.08, -0.08), P(-0.08, -0.26)], lw)
        _poly(s, color, [P(0.4, 0.4), P(0.08, 0.08)], lw)
        _poly(s, color, [P(0.26, 0.08), P(0.08, 0.08), P(0.08, 0.26)], lw)
    elif kind == "extract":  # arrows pulling out
        _poly(s, color, [P(-0.08, -0.08), P(-0.4, -0.4)], lw)
        _poly(s, color, [P(-0.4, -0.22), P(-0.4, -0.4), P(-0.22, -0.4)], lw)
        _poly(s, color, [P(0.08, 0.08), P(0.4, 0.4)], lw)
        _poly(s, color, [P(0.4, 0.22), P(0.4, 0.4), P(0.22, 0.4)], lw)
    elif kind == "play":
        _poly(s, color, [P(-0.22, -0.34), P(0.34, 0), P(-0.22, 0.34)], lw, closed=True)
    elif kind == "wrench":
        _arc(s, color, P(0.18, -0.18), size * 0.18, 200, 520 - 70, lw)
        _line(s, color, P(0.05, -0.05), P(-0.36, 0.36), lw * 1.3)
    elif kind == "sliders":
        r = size * 0.095
        for dy, knob in ((-0.3, 0.18), (0.0, -0.2), (0.3, 0.06)):
            y = cy + dy * size
            kx = cx + knob * size
            _line(s, color, (cx - size * 0.38, y), (kx - r - lw * 0.6, y), lw)
            _line(s, color, (kx + r + lw * 0.6, y), (cx + size * 0.38, y), lw)
            _arc(s, color, (kx, y), r, 0, 360, lw)
    elif kind == "registry":  # a grid of keys
        for row in range(3):
            y = cy - size * 0.28 + row * size * 0.28
            pygame.draw.rect(s, color, (cx - size * 0.4, y - size * 0.08, size * 0.16, size * 0.16), int(lw * 0.9))
            _line(s, color, (cx - size * 0.14, y), (cx + size * 0.4, y), lw)
    elif kind == "stop":
        _arc(s, color, (cx, cy), size * 0.4, 0, 360, lw)
        _line(s, color, P(-0.28, 0.28), P(0.28, -0.28), lw)
    elif kind == "trash":
        can = pygame.Rect(0, 0, size * 0.56, size * 0.6)
        can.midtop = (cx, cy - size * 0.22)
        pygame.draw.rect(s, color, can, int(lw), border_radius=int(size * 0.06))
        _line(s, color, P(-0.4, -0.3), P(0.4, -0.3), lw)
        _line(s, color, P(-0.1, -0.4), P(0.1, -0.4), lw)
        for dx in (-0.12, 0.12):
            _line(s, color, P(dx, -0.1), P(dx, 0.26), lw * 0.8)
    elif kind == "warning":
        _poly(s, color, [P(0, -0.42), P(0.44, 0.36), P(-0.44, 0.36)], lw, closed=True)
        _line(s, color, P(0, -0.12), P(0, 0.1), lw)
        pygame.draw.circle(s, color, P(0, 0.22), lw * 0.7)
    elif kind == "wine":  # a wine glass
        _arc(s, color, (cx, cy - size * 0.12), size * 0.24, 180, 360, lw)
        _line(s, color, P(-0.24, -0.12), P(-0.24, -0.38), lw)
        _line(s, color, P(0.24, -0.12), P(0.24, -0.38), lw)
        pygame.draw.polygon(s, color, [(cx + (size * 0.2) * math.cos(math.radians(a)),
                                         cy - size * 0.1 - size * 0.2 * math.sin(math.radians(a)))
                                        for a in range(180, 361, 6)])
        _line(s, color, P(0, 0.12), P(0, 0.38), lw)
        _line(s, color, P(-0.16, 0.4), P(0.16, 0.4), lw)
    else:
        _arc(s, color, (cx, cy), size * 0.35, 0, 360, lw)


# ------------------------------------------------------------------ input

PAD = "keyboard"


def pad_style() -> str:
    if pygame.joystick.get_count() == 0:
        return "keyboard"
    name = " ".join(pygame.joystick.Joystick(i).get_name().lower() for i in range(pygame.joystick.get_count()))
    if any(k in name for k in ("sony", "playstation", "dualsense", "dualshock")):
        return "playstation"
    if any(k in name for k in ("nintendo", "switch", "pro controller")):
        return "nintendo"
    return "xbox"


# Button glyphs: what the button is labelled on each pad, and its colour
GLYPH = {
    "xbox": {"A": ("A", (96, 186, 70)), "B": ("B", (220, 70, 60)), "X": ("X", (60, 130, 220)), "Y": ("Y", (235, 185, 40))},
    "playstation": {"A": ("✕", (120, 160, 230)), "B": ("○", (230, 100, 100)), "X": ("□", (220, 130, 200)), "Y": ("△", (80, 200, 170))},
    "nintendo": {"A": ("B", (200, 200, 210)), "B": ("A", (200, 200, 210)), "X": ("Y", (200, 200, 210)), "Y": ("X", (200, 200, 210))},
    "keyboard": {"A": ("Enter", None), "B": ("Esc", None), "X": ("X", None), "Y": ("Y", None)},
}
SHOULDER = {"LB": ("LB", "L1", "L", "PgUp"), "RB": ("RB", "R1", "R", "PgDn"), "START": ("Start", "Options", "+", "Space")}


def key_glyph(key: str, x: int, cy: int) -> int:
    """Draw a button glyph; returns its width."""
    style = PAD
    if key in GLYPH["xbox"]:
        label, color = GLYPH[style][key]
    else:
        label = SHOULDER[key][("xbox", "playstation", "nintendo", "keyboard").index(style)]
        color = None
    if style == "playstation" and key in GLYPH["xbox"]:
        # Drawn, not typed: the fonts on the box may lack these symbols
        r = S(13)
        c = (x + r, cy)
        pygame.draw.circle(screen, (40, 44, 52), c, r)
        lw, a = max(2, S(2)), S(6)
        if key == "A":
            pygame.draw.line(screen, color, (c[0] - a, c[1] - a), (c[0] + a, c[1] + a), lw)
            pygame.draw.line(screen, color, (c[0] + a, c[1] - a), (c[0] - a, c[1] + a), lw)
        elif key == "B":
            pygame.draw.circle(screen, color, c, a + 1, lw)
        elif key == "X":
            pygame.draw.rect(screen, color, (c[0] - a, c[1] - a, 2 * a, 2 * a), lw)
        else:
            pygame.draw.polygon(screen, color, [(c[0], c[1] - a - 1), (c[0] + a + 1, c[1] + a - 1),
                                                (c[0] - a - 1, c[1] + a - 1)], lw)
        return 2 * r
    img = FONTS["key"].render(label, True, BG if color else FG)
    if color and len(label) == 1:
        r = S(13)
        pygame.draw.circle(screen, color, (x + r, cy), r)
        screen.blit(img, img.get_rect(center=(x + r, cy)))
        return 2 * r
    rect = pygame.Rect(x, cy - S(13), img.get_width() + S(16), S(26))
    pygame.draw.rect(screen, TRACK, rect, border_radius=S(7))
    screen.blit(img, img.get_rect(center=rect.center))
    return rect.w


def footer(hints: list[tuple[str, str]], status: str = "") -> None:
    h = S(54)
    pygame.draw.rect(screen, FOOTER_BG, (0, H - h, W, h))
    pygame.draw.line(screen, LINE, (0, H - h), (W, H - h), 1)
    cy = H - h // 2
    # Measure first (glyphs drawn off-screen), so the hints can be right-aligned
    widths = [key_glyph(key, -W, cy) + S(8) + FONTS["body"].size(label)[0] for key, label in hints]
    x = W - S(48) - sum(widths) - S(28) * max(0, len(hints) - 1)
    if status:
        text(fit(status, "body", max(0, x - S(96))), "body", MUTED, (S(48), cy - FONTS["body"].get_height() // 2))
    for (key, label), w in zip(hints, widths):
        gw = key_glyph(key, x, cy)
        text(label, "body", FG, (x + gw + S(8), cy - FONTS["body"].get_height() // 2))
        x += w + S(28)


def header(title: str, subtitle: str, kind: str = "windows", chips: list[str] = ()) -> int:
    x, y = S(48), S(30)
    box = pygame.Rect(x, y, S(56), S(56))
    pygame.draw.rect(screen, CARD, box, border_radius=S(14))
    icon(kind, box.center, S(34), ACCENT)
    text(fit(title, "hero", W // 2), "hero", FG, (box.right + S(16), y + S(2)))
    text(fit(subtitle, "small", W // 2), "small", MUTED, (box.right + S(16), y + S(38)))
    cx = W - S(48)
    for c in reversed(list(chips)):
        r = chip(c, (cx, y + S(16)), TEXT_SOFT, CARD, right=True)
        cx = r.x - S(8)
    return box.bottom + S(28)


TOAST = {"text": "", "until": 0.0}


def toast(msg: str) -> None:
    TOAST["text"], TOAST["until"] = msg, time.time() + 3.5


def draw_toast() -> None:
    if not TOAST["text"] or time.time() > TOAST["until"]:
        return
    img = FONTS["body"].render(TOAST["text"], True, ON_ACCENT)
    r = pygame.Rect(0, 0, img.get_width() + S(28), img.get_height() + S(14))
    r.midbottom = (W // 2, H - S(70))
    pygame.draw.rect(screen, ACCENT, r, border_radius=r.h // 2)
    screen.blit(img, img.get_rect(center=r.center))


# ------------------------------------------------------------------ screen stack

STACK: list = []


def push(s):
    STACK.append(s)


def pop():
    if len(STACK) > 1:
        STACK.pop()
        STACK[-1].on_return()


class Screen:
    def on_return(self):
        pass

    def action(self, act: str):
        pass

    def draw(self):
        pass


def list_window(count, idx, rows):
    return 0 if count <= rows else max(0, min(idx - rows // 2, count - rows))


def draw_row(rect, selected, title, subtitle="", right="", ico="", dim=False, accent=None, check=None):
    tile(rect, selected, radius=S(12), accent=accent)
    x = rect.x + S(20)
    tcol = TEXT_FAINT if dim else FG
    if ico:
        isz = min(S(30), rect.h - S(22))
        icon(ico, (x + isz // 2, rect.centery), isz, TEXT_FAINT if dim else ((accent or ACCENT) if selected else ICON_IDLE))
        x += isz + S(18)
    rw = 0
    if check is not None:
        r = S(13)
        c = (rect.right - S(22) - r, rect.centery)
        if check:
            badge(c, r, accent or ACCENT)
        else:
            empty_box(c, r, MUTED)
        rw = 2 * r + S(18)
    if right:
        img = FONTS["small"].render(right, True, (accent or ACCENT) if selected and not dim else MUTED)
        screen.blit(img, (rect.right - S(20) - rw - img.get_width(), rect.centery - img.get_height() // 2))
        rw += img.get_width() + S(16)
    tw = rect.right - S(20) - rw - x
    if subtitle:
        y = rect.centery - (FONTS["tile"].get_height() + FONTS["small"].get_height() + S(2)) // 2
        text(fit(title, "tile", tw), "tile", tcol, (x, y))
        text(fit(subtitle, "small", tw), "small", MUTED if not dim else TEXT_FAINT, (x, y + FONTS["tile"].get_height() + S(2)))
    else:
        text(fit(title, "tile", tw), "tile", tcol, (x, rect.centery - FONTS["tile"].get_height() // 2))


# ------------------------------------------------------------------ home

class Home(Screen):
    def __init__(self):
        self.sel = 0
        self.refresh()

    def refresh(self):
        self.games = core.scan_games()
        try:
            self.free = core.human_size(core.shutil.disk_usage(core.P("/userdata")).free)
        except OSError:
            self.free = "?"
        self.items = [
            ("games", "My Windows games", f"{len(self.games)} in roms/windows",
             "Pick the .exe a game starts, compress or extract it, add Visual C++, DirectX and other "
             "components, and fix its Wine bottle."),
            ("backup", "Bottle backups", f"{len(core.list_backups())} saved",
             "Restore a game's Wine settings and saves from a backup."),
            ("help", "Help", "How it all works", "What a launcher, a bottle and a component are."),
        ]
        self.tiles = len(self.items)
        if core.old_winconfig_found():
            self.items.append(("winconfig", "Remove the old Winconfig",
                               "Winconfig (DRL Edition) is still installed. This app replaces it.", ""))
        queued = core.queued_installers()
        if queued:
            self.items.append(("queued", f"Clear {len(queued)} stuck installer(s)",
                               "Left by the old Wine Dependencies add-on. While they fail, Windows games don't start.", ""))
        self.sel = min(self.sel, len(self.items) - 1)

    def on_return(self):
        self.refresh()

    def rects(self):
        top = S(150)
        n = self.tiles
        gap = S(20)
        w = (W - 2 * S(48) - gap * (n - 1)) // n
        h = S(250)
        rs = [pygame.Rect(S(48) + i * (w + gap), top, w, h) for i in range(n)]
        y = top + h + S(26)
        for _ in self.items[n:]:
            rs.append(pygame.Rect(S(48), y, W - 2 * S(48), S(84)))
            y += S(84) + S(16)
        return rs

    def action(self, act):
        n = self.tiles
        if act in ("left", "right") and self.sel < n:
            self.sel = max(0, min(n - 1, self.sel + (1 if act == "right" else -1)))
        elif act == "down" and self.sel < len(self.items) - 1:
            self.sel = n if self.sel < n else self.sel + 1
        elif act == "up" and self.sel >= n:
            self.sel = self.sel - 1 if self.sel > n else 0
        elif act == "accept":
            kind = self.items[self.sel][0]
            if kind == "games":
                push(Games())
            elif kind == "backup":
                push(BackupsScreen())
            elif kind == "help":
                push(Help())
            elif kind == "winconfig":
                push(Confirm("Remove the old Winconfig?",
                             "BUA's Winconfig uninstaller runs: it removes the DRL programs, the shared Wine "
                             "prefix, its Ports entry and settings. Your games stay as they are.",
                             "Remove", lambda: push(Job("Removing the old Winconfig", core.remove_old_winconfig())),
                             danger=True))
            elif kind == "queued":
                names = core.queued_installers()
                shown = ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
                push(Confirm(f"Clear {len(names)} stuck installer(s)?",
                             f"Deletes {shown} from /userdata/system/wine/exe. Batocera tries to run what is "
                             "there before every Windows game starts, and if one fails the game doesn't start. On "
                             "the default runner, wine-tkg, these installers fail. Add Visual C++ to a game from "
                             "its own page instead.",
                             "Clear", lambda: (core.remove_queued_installers(), toast("Cleared"), self.refresh()),
                             danger=True))
        elif act == "back":
            push(Confirm("Close Windows Game Tools?", "", "Close", lambda: sys.exit(0)))

    def draw(self):
        draw_background()
        header(APP, "Set up, pack and fix Windows games for Batocera", "windows",
               [f"{len(self.games)} games", f"{self.free} free"])
        for i, (rect, (kind, title, sub, desc)) in enumerate(zip(self.rects(), self.items)):
            sel = i == self.sel
            if i >= self.tiles:  # banners: title, then the explanation in `sub`
                tile(rect, sel, accent=WARN)
                icon("warning", (rect.x + S(48), rect.centery), S(36), WARN)
                text(title, "tile", FG, (rect.x + S(88), rect.y + S(16)))
                text(fit(sub, "body", rect.w - S(140)), "body", MUTED, (rect.x + S(88), rect.y + S(46)))
                continue
            tile(rect, sel)
            box = pygame.Rect(rect.x + S(22), rect.y + S(22), S(64), S(64))
            pygame.draw.rect(screen, CHIP_BG if sel else PANEL_DARK, box, border_radius=S(16))
            icon(kind, box.center, S(38), ACCENT if sel else ICON_IDLE)
            text(fit(title, "tile", rect.w - S(44)), "tile", FG, (rect.x + S(22), box.bottom + S(18)))
            text(fit(sub, "small", rect.w - S(44)), "small", ACCENT if sel else MUTED,
                 (rect.x + S(22), box.bottom + S(46)))
            draw_wrapped(desc, "small", MUTED, rect.x + S(22), box.bottom + S(76), rect.w - S(44), gap=3)
        footer([("A", "Open"), ("B", "Close")], f"v{core.VERSION}")


# ------------------------------------------------------------------ games

KIND_ICON = {"folder": "folder", "wsquashfs": "compress", "archive": "archive", "exe": "play"}


class Games(Screen):
    def __init__(self):
        self.sel = 0
        self.refresh()

    def refresh(self):
        self.games = core.scan_games()
        self.sel = min(self.sel, max(0, len(self.games) - 1))

    def on_return(self):
        self.refresh()

    def action(self, act):
        n = len(self.games)
        if act in ("up", "down") and n:
            self.sel = (self.sel + (1 if act == "down" else -1)) % n
        elif act in ("lb", "rb") and n:
            self.sel = max(0, min(n - 1, self.sel + (8 if act == "rb" else -8)))
        elif act == "accept" and n:
            push(GameScreen(self.games[self.sel]))
        elif act == "y":
            self.refresh()
            toast("List refreshed")
        elif act == "back":
            pop()

    def draw(self):
        draw_background()
        ready = sum(1 for g in self.games if g.status in ("Ready", "Compressed", "Wine prefix", "Single .exe"))
        top = header("My Windows games", core.ROMS, "games",
                     [f"{ready} ready", f"{len(self.games) - ready} need a look"])
        list_w = int(W * 0.56)
        if not self.games:
            r = pygame.Rect(S(48), top, W - S(96), S(140))
            tile(r)
            text("No Windows games yet", "title", FG, (r.x + S(28), r.y + S(30)))
            draw_wrapped("Copy a game folder, a .zip/.7z/.rar or a .wsquashfs into roms/windows, "
                         "then press Y to look again.", "body", MUTED, r.x + S(28), r.y + S(70), r.w - S(56))
            footer([("Y", "Refresh"), ("B", "Back")])
            return
        pitch = S(78)
        rows = max(1, (H - S(54) - S(16) - top) // pitch)
        first = list_window(len(self.games), self.sel, rows)
        for i in range(first, min(len(self.games), first + rows)):
            g = self.games[i]
            r = pygame.Rect(S(48), top + (i - first) * pitch, list_w - S(48), pitch - S(12))
            warn = g.status not in ("Ready", "Compressed", "Wine prefix", "Single .exe")
            draw_row(r, i == self.sel, g.name, g.file, "", KIND_ICON[g.kind])
            c = chip(g.status, (r.right - S(18), r.centery - S(13)),
                     BG if warn else CHIP_FG, WARN if warn else CHIP_BG, right=True)
            del c
        # details of the selected game
        g = self.games[self.sel]
        panel = pygame.Rect(list_w + S(20), top, W - list_w - S(68), H - top - S(54) - S(24))
        tile(panel, fill=PANEL_DARK)
        x, y, w = panel.x + S(26), panel.y + S(24), panel.w - S(52)
        text(fit(g.name, "title", w), "title", FG, (x, y))
        y += S(40)
        facts = [("Type", {"folder": "Game folder", "wsquashfs": "Compressed game (.wsquashfs)",
                           "archive": "Archive", "exe": "Single program"}[g.kind]),
                 ("Starts", g.launcher or ("-" if g.kind == "folder" else "Batocera decides")),
                 ("Wine bottle", ", ".join(os.path.basename(os.path.dirname(b)) for b in g.bottles)
                  if g.bottles else "None yet (made on first start)")]
        for k, v in facts:
            text(k, "small", MUTED, (x, y))
            y = draw_wrapped(v, "body", FG, x, y + S(20), w) + S(10)
        y += S(6)
        draw_wrapped(advice(g), "body", TEXT_SOFT, x, y, w)
        footer([("A", "Open"), ("Y", "Refresh"), ("B", "Back")], f"{self.sel + 1} of {len(self.games)}")


def advice(g: core.Game) -> str:
    if g.kind == "archive":
        return "Extract it first: Batocera can't start a game from this kind of archive."
    if g.needs_setup:
        return "Batocera doesn't know which .exe starts this game. Open it and choose one."
    if g.status == "Folder needs .pc":
        return "Open it and choose the .exe again: the folder gets the .pc ending Batocera looks for."
    if g.kind == "folder":
        return "Ready to play. Compressing it to .wsquashfs saves space and keeps the files untouched."
    return "Ready to play."


class GameScreen(Screen):
    def __init__(self, game: core.Game):
        self.game = game
        self.sel = 0
        self.bottle_i = 0
        self.build()

    def on_return(self):
        # the game may have been renamed, compressed or extracted
        for g in core.scan_games():
            if g.path == self.game.path or g.name == self.game.name and g.kind == self.game.kind:
                self.game = g
                break
        else:
            self.game.bottles = core.find_bottles(self.game.file)
        self.build()

    @property
    def bottle(self):
        b = self.game.bottles
        return b[self.bottle_i % len(b)] if b else None

    def build(self):
        g, b = self.game, bool(self.game.bottles)
        nob = "Start the game once from Batocera first: that makes its Wine bottle."
        # Tools that run Wine need the Wine version the bottle was made with
        w, nowine = b, nob
        if b and not core.runner_bin(self.bottle):
            w = False
            nowine = (f"Its Wine version ({os.path.basename(os.path.dirname(self.bottle))}) "
                      "isn't installed anymore.")
        A = []
        if g.kind == "folder":
            A.append(("exe", "play", "Choose the .exe to start",
                      f"Now: {g.launcher}" if g.launcher else "Writes autorun.cmd and adds .pc to the folder", ""))
            A.append(("compress", "compress", "Compress to .wsquashfs", "Packs the folder into one read-only file",
                      "" if (g.launcher or g.file.endswith(".wine")) else "Choose the .exe first"))
        if g.kind in ("wsquashfs", "archive"):
            A.append(("extract", "extract", "Extract to a game folder", "Unpacks next to it; the original stays", ""))
        A += [
            ("tricks", "runtime", "Install components in this game", "Visual C++, DirectX, .NET... (winetricks)", "" if w else nowine),
            ("winecfg", "sliders", "Wine settings", "winecfg for this game's bottle", "" if w else nowine),
            ("regedit", "registry", "Registry editor", "regedit for this game's bottle", "" if w else nowine),
            ("explorer", "folder", "File explorer", "Browse the bottle's C: drive", "" if w else nowine),
            ("kill", "stop", "Stop stuck Wine programs", "Ends everything running in this bottle", "" if w else nowine),
            ("backup", "backup", "Back up the bottle", "Settings, saves, installed components", "" if b else nob),
            ("restore", "backup", "Restore a bottle backup", f"{len(core.list_backups(g.file))} for this game",
             "" if core.list_backups(g.file) else "No backups for this game yet"),
            ("delete", "trash", "Reset the bottle", "Deletes it; Batocera makes a fresh one on next start", "" if b else nob),
        ]
        self.actions = A
        self.sel = min(self.sel, len(A) - 1)

    def action(self, act):
        n = len(self.actions)
        if act in ("up", "down"):
            self.sel = (self.sel + (1 if act == "down" else -1)) % n
        elif act in ("lb", "rb") and len(self.game.bottles) > 1:
            self.bottle_i += 1 if act == "rb" else -1
            self.build()  # each bottle may use a different Wine version
        elif act == "back":
            pop()
        elif act == "accept":
            key, _i, title, _s, why = self.actions[self.sel]
            if why:
                toast(why)
                return
            self.run(key, title)

    def run(self, key, title):
        g, b = self.game, self.bottle
        if key == "exe":
            push(ExePicker(g))
        elif key == "compress":
            push(Confirm("Compress " + g.name + "?",
                         "Packs the folder into " + g.name + ".wsquashfs. Saves and settings live in the bottle, "
                         "so they are not affected. Keep the original folder?",
                         "Keep folder", lambda: push(Job("Compressing " + g.name, core.compress_game(g, False))),
                         alt=("Delete folder", lambda: push(Job("Compressing " + g.name, core.compress_game(g, True))))))
        elif key == "extract":
            push(Job("Extracting " + g.name, core.extract_game(g)))
        elif key == "tricks":
            push(VerbsScreen(g, b))
        elif key in ("winecfg", "regedit", "explorer"):
            external(lambda: core.run_wine_tool(b, key))
            toast(title + " closed")
        elif key == "kill":
            core.kill_wine(b)
            toast("Wine programs stopped")
        elif key == "backup":
            push(Job("Backing up " + g.name, core.backup_bottle(b)))
        elif key == "restore":
            push(BackupsScreen(g.file))
        elif key == "delete":
            push(Confirm("Reset " + g.name + "'s bottle?",
                         "Deletes " + b.replace(core.ROOT, "") + ". Wine settings, components installed here and "
                         "saves kept inside the bottle are lost. Back it up first if unsure.",
                         "Delete", lambda: (core.delete_bottle(b), toast("Bottle deleted")), danger=True))

    def draw(self):
        draw_background()
        g = self.game
        chips = [g.status]
        if g.bottles:
            runner = os.path.basename(os.path.dirname(self.bottle))
            chips.append(f"Bottle: {runner}" + (f" ({self.bottle_i % len(g.bottles) + 1}/{len(g.bottles)})"
                                                if len(g.bottles) > 1 else ""))
        top = header(g.name, g.file, KIND_ICON[g.kind], chips)
        pitch = S(72)
        rows = max(1, (H - S(54) - S(16) - top) // pitch)
        first = list_window(len(self.actions), self.sel, rows)
        list_w = int(W * 0.56)
        for i in range(first, min(len(self.actions), first + rows)):
            key, ic, title, sub, why = self.actions[i]
            r = pygame.Rect(S(48), top + (i - first) * pitch, list_w - S(48), pitch - S(12))
            draw_row(r, i == self.sel, title, why or sub, "", ic, dim=bool(why),
                     accent=DANGER if key == "delete" else None)
        panel = pygame.Rect(list_w + S(20), top, W - list_w - S(68), H - top - S(54) - S(24))
        tile(panel, fill=PANEL_DARK)
        x, y, w = panel.x + S(26), panel.y + S(24), panel.w - S(52)
        key, ic, title, sub, why = self.actions[self.sel]
        icon(ic, (x + S(20), y + S(20)), S(36), DANGER if key == "delete" else ACCENT)
        y = draw_wrapped(title, "title", FG, x + S(56), y + S(6), w - S(56)) + S(18)
        y = draw_wrapped(EXPLAIN.get(key, sub), "body", TEXT_SOFT, x, y, w) + S(14)
        if why:
            draw_wrapped(why, "body", WARN, x, y, w)
        hints = [("A", "Select")]
        if len(g.bottles) > 1:
            hints.append(("RB", "Other bottle"))
        footer(hints + [("B", "Back")])


EXPLAIN = {
    "exe": "Batocera starts a game folder through its autorun.cmd. Pick the game's own .exe; installers, "
           "redistributables and crash reporters are listed last. The old autorun.cmd is kept as autorun.cmd.bak.",
    "compress": "A .wsquashfs is the whole game in one compressed, read-only file. Batocera mounts it when the "
                "game starts. Uses zstd, which is fast to start from.",
    "extract": "Unpacks into a folder ending in .pc (or .wine when it holds a Wine prefix). The .wsquashfs or "
               "archive is kept; delete it yourself once the game runs.",
    "tricks": "Runs winetricks inside this game's bottle only. Use it when a game asks for a missing DLL. "
              "Downloads come from Microsoft and the component's own site.",
    "winecfg": "Windows version, graphics, audio and DLL overrides for this one game.",
    "regedit": "The Windows registry of this game's bottle.",
    "explorer": "A Windows-style file browser inside the bottle.",
    "kill": "Use when a game or tool hangs and won't close.",
    "backup": "Saves the whole bottle to /userdata/saves/windows-game-tools. Do this before installing "
              "components or changing settings.",
    "restore": "Puts a saved bottle back. The current bottle is replaced.",
    "delete": "Deletes this game's bottle. The game files themselves stay. Batocera makes a fresh bottle the "
              "next time the game starts.",
}


class ExePicker(Screen):
    def __init__(self, game):
        self.game = game
        self.exes = core.list_exes(game)
        self.sel = 0
        if game.launcher:
            for i, (rel, _s, _l) in enumerate(self.exes):
                if rel == game.launcher:
                    self.sel = i

    def action(self, act):
        n = len(self.exes)
        if act in ("up", "down") and n:
            self.sel = (self.sel + (1 if act == "down" else -1)) % n
        elif act == "back":
            pop()
        elif act == "accept" and n:
            ok, msg = core.set_launcher(self.game, self.exes[self.sel][0])
            toast(msg)
            pop()

    def draw(self):
        draw_background()
        top = header("Which .exe starts " + self.game.name + "?", f"{len(self.exes)} programs found", "play")
        if not self.exes:
            draw_wrapped("No .exe files in this folder.", "body", MUTED, S(48), top, W - S(96))
            footer([("B", "Back")])
            return
        pitch = S(72)
        rows = max(1, (H - S(54) - S(16) - top) // pitch)
        first = list_window(len(self.exes), self.sel, rows)
        for i in range(first, min(len(self.exes), first + rows)):
            rel, size, likely = self.exes[i]
            r = pygame.Rect(S(48), top + (i - first) * pitch, W - S(96), pitch - S(12))
            d, f = os.path.split(rel)
            draw_row(r, i == self.sel, f, d or "In the game's main folder", core.human_size(size), "play",
                     dim=not likely, check=(rel == self.game.launcher) if self.game.launcher else None)
            if i == 0 and likely:
                chip("Best guess", (r.right - S(150), r.centery - S(13)), ON_ACCENT, ACCENT, right=True)
        footer([("A", "Use this one"), ("B", "Back")])


# ------------------------------------------------------------------ checklists

class Checklist(Screen):
    """A list of things to tick, grouped, with a button at the end."""
    title = ""
    subtitle = ""
    kind = "runtime"

    def __init__(self):
        self.sel = 0
        self.ticked: set = set()

    # rows: (key, title, group, state_text, state_color)
    def rows(self):
        return []

    def button(self):
        return f"Install {len(self.ticked)} ticked" if self.ticked else "Tick something first"

    def go(self):
        pass

    def action(self, act):
        rows = self.rows()
        n = len(rows) + 1
        if act in ("up", "down"):
            self.sel = (self.sel + (1 if act == "down" else -1)) % n
        elif act == "back":
            pop()
        elif act in ("start", "x") and self.ticked:
            self.go()
        elif act == "accept":
            if self.sel == len(rows):
                if self.ticked:
                    self.go()
                return
            key = rows[self.sel][0]
            self.ticked ^= {key}

    def side(self, panel):
        pass

    def draw(self):
        draw_background()
        rows = self.rows()
        top = header(self.title, self.subtitle, self.kind, [f"{len(self.ticked)} ticked"])
        list_w = int(W * 0.6)
        pitch = S(58)
        # Lay out with group headings
        items = []
        last = None
        for i, row in enumerate(rows):
            if row[2] != last:
                items.append(("head", row[2]))
                last = row[2]
            items.append(("row", i))
        items.append(("button", len(rows)))
        sel_pos = next(p for p, it in enumerate(items) if it[0] != "head" and it[1] == self.sel)
        avail = H - S(54) - S(16) - top
        nfit = max(3, avail // pitch)
        first = list_window(len(items), sel_pos, nfit)
        y = top
        for it in items[first:first + nfit]:
            if it[0] == "head":
                text(it[1].upper(), "small", MUTED, (S(52), y + S(22)))
                y += pitch - S(10)
                continue
            if it[0] == "button":
                r = pygame.Rect(S(48), y + S(6), list_w - S(48), pitch - S(10))
                sel = self.sel == it[1]
                pygame.draw.rect(screen, ACCENT if self.ticked else TRACK, r, border_radius=S(12))
                if sel:
                    pygame.draw.rect(screen, FG, r, width=max(2, S(3)), border_radius=S(12))
                lbl = self.button()
                img = FONTS["tile"].render(lbl, True, ON_ACCENT if self.ticked else MUTED)
                screen.blit(img, img.get_rect(center=r.center))
                y += pitch
                continue
            key, title, _g, state, scol = rows[it[1]]
            r = pygame.Rect(S(48), y, list_w - S(48), pitch - S(10))
            draw_row(r, self.sel == it[1], title, "", "", "", check=key in self.ticked)
            if state:
                chip(state, (r.right - S(64), r.centery - S(13)), BG, scol, right=True)
            y += pitch
        panel = pygame.Rect(list_w + S(20), top, W - list_w - S(68), H - top - S(54) - S(24))
        tile(panel, fill=PANEL_DARK)
        self.side(panel)
        footer([("A", "Tick"), ("START", "Install"), ("B", "Back")])


class VerbsScreen(Checklist):
    kind = "runtime"

    def __init__(self, game, bottle):
        super().__init__()
        self.game, self.bottle = game, bottle
        self.title = "Components for " + game.name
        self.subtitle = "In " + bottle.replace(core.ROOT, "")
        self.have = core.installed_verbs(bottle)

    def on_return(self):
        self.have = core.installed_verbs(self.bottle)
        self.ticked -= self.have

    def rows(self):
        return [(v.key, v.title, v.group, "Installed" if v.key in self.have else "", SUCCESS)
                for v in core.VERBS]

    def go(self):
        order = [v.key for v in core.VERBS if v.key in self.ticked]
        push(Confirm("Install " + str(len(order)) + " component(s)?",
                     "Back up the bottle first if this game already works: some components can't be removed "
                     "again. Installing takes a few minutes each; .NET can take much longer.",
                     "Install", lambda: push(Job("Installing in " + self.game.name,
                                                 core.winetricks_job(self.bottle, order))),
                     alt=("Back up first", lambda: push(Job("Backing up " + self.game.name,
                                                            core.backup_bottle(self.bottle))))))

    def side(self, panel):
        x, y, w = panel.x + S(26), panel.y + S(24), panel.w - S(52)
        text("Only for this game", "title", FG, (x, y))
        draw_wrapped(
            "These install into this game's bottle only. Tick what the game asks for: an error about a "
            "missing MSVCP140.dll means Visual C++ 2015-2022, d3dx9_43.dll means Direct3D 9, and so on.\n\n"
            "\"Installed\" means it is already in this bottle.", "body", TEXT_SOFT, x, y + S(40), w)


# ------------------------------------------------------------------ backups

class BackupsScreen(Screen):
    def __init__(self, file=None):
        self.file = file
        self.sel = 0
        self.refresh()

    def refresh(self):
        self.items = core.list_backups(self.file)
        self.sel = min(self.sel, max(0, len(self.items) - 1))

    def on_return(self):
        self.refresh()

    def action(self, act):
        n = len(self.items)
        if act in ("up", "down") and n:
            self.sel = (self.sel + (1 if act == "down" else -1)) % n
        elif act == "back":
            pop()
        elif act == "accept" and n:
            b = self.items[self.sel]
            push(Confirm("Restore this backup?", f"{b.bottle[:-5]}, saved {b.when}. The game's current bottle "
                         "is replaced by it.", "Restore", lambda: push(Job("Restoring", core.restore_backup(b)))))
        elif act == "x" and n:
            b = self.items[self.sel]
            push(Confirm("Delete this backup?", f"{b.bottle[:-5]}, saved {b.when} ({core.human_size(b.size)}).",
                         "Delete", lambda: (os.remove(b.path), toast("Backup deleted")), danger=True))

    def draw(self):
        draw_background()
        top = header("Bottle backups", core.BACKUPS, "backup", [f"{len(self.items)} saved"])
        if not self.items:
            r = pygame.Rect(S(48), top, W - S(96), S(120))
            tile(r)
            draw_wrapped("No backups yet. Open a game and choose \"Back up the bottle\".", "body", MUTED,
                         r.x + S(28), r.y + S(44), r.w - S(56))
            footer([("B", "Back")])
            return
        pitch = S(72)
        rows = max(1, (H - S(54) - S(16) - top) // pitch)
        first = list_window(len(self.items), self.sel, rows)
        for i in range(first, min(len(self.items), first + rows)):
            b = self.items[i]
            r = pygame.Rect(S(48), top + (i - first) * pitch, W - S(96), pitch - S(12))
            draw_row(r, i == self.sel, b.bottle[:-5], f"Saved {b.when} · runner {b.runner}",
                     core.human_size(b.size), "backup")
        footer([("A", "Restore"), ("X", "Delete"), ("B", "Back")])


# ------------------------------------------------------------------ dialogs and jobs

class Confirm(Screen):
    def __init__(self, title, body, yes, on_yes, danger=False, alt=None):
        self.title, self.body, self.on_yes, self.danger = title, body, on_yes, danger
        self.buttons = [(yes, on_yes)] + ([alt] if alt else []) + [("Cancel", None)]
        self.sel = len(self.buttons) - 1 if danger else 0

    def action(self, act):
        if act in ("left", "right", "up", "down"):
            self.sel = (self.sel + (1 if act in ("right", "down") else -1)) % len(self.buttons)
        elif act == "back":
            pop()
        elif act == "accept":
            fn = self.buttons[self.sel][1]
            STACK.remove(self)
            if fn:
                fn()
            if STACK and STACK[-1] is not None:
                STACK[-1].on_return()

    def draw(self):
        under = STACK[STACK.index(self) - 1] if STACK.index(self) > 0 else None
        if under:
            under.draw()
        shade = pygame.Surface((W, H), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 165))
        screen.blit(shade, (0, 0))
        w = min(W - S(200), S(720))
        lines = wrap(self.body, "body", w - S(64)) if self.body else []
        h = S(120) + len(lines) * (FONTS["body"].get_height() + S(4)) + S(80)
        r = pygame.Rect(0, 0, w, h)
        r.center = (W // 2, H // 2)
        tile(r, radius=S(20), fill=DIALOG_FILL)
        pygame.draw.rect(screen, DANGER if self.danger else DIALOG_BORDER, r, width=max(1, S(2)), border_radius=S(20))
        y = draw_wrapped(self.title, "title", FG, r.x + S(32), r.y + S(28), w - S(64)) + S(10)
        y = draw_wrapped(self.body, "body", TEXT_SOFT, r.x + S(32), y, w - S(64)) if self.body else y
        bw = (w - S(64) - S(16) * (len(self.buttons) - 1)) // len(self.buttons)
        for i, (label, _fn) in enumerate(self.buttons):
            b = pygame.Rect(r.x + S(32) + i * (bw + S(16)), r.bottom - S(28) - S(52), bw, S(52))
            sel = i == self.sel
            fill = (DANGER if self.danger and i == 0 else SELECT) if sel else PANEL_DARK
            pygame.draw.rect(screen, fill, b, border_radius=S(12))
            img = FONTS["tile"].render(fit(label, "tile", bw - S(16)), True, ON_ACCENT if sel else FG)
            screen.blit(img, img.get_rect(center=b.center))
        footer([("A", "Choose"), ("B", "Cancel")])


class Job(Screen):
    """Runs a core job on a thread and shows its progress."""

    def __init__(self, title, gen):
        self.title = title
        self.q: queue.Queue = queue.Queue()
        self.frac = 0.0
        self.status = "Starting..."
        self.lines: list[str] = []
        self.result = None  # ("done"|"error", message)
        self.started = time.time()
        threading.Thread(target=self.worker, args=(gen,), daemon=True).start()

    def worker(self, gen):
        try:
            for ev in gen:
                self.q.put(ev)
        except Exception as e:  # noqa: BLE001 - shown to the user
            self.q.put(("error", f"{type(e).__name__}: {e}"))
        self.q.put(("end",))

    def pump(self):
        while True:
            try:
                ev = self.q.get_nowait()
            except queue.Empty:
                return
            if ev[0] == "progress":
                self.frac = ev[1]
                if ev[2]:
                    self.status = ev[2]
            elif ev[0] == "log":
                self.lines = (self.lines + [ev[1]])[-200:]
            elif ev[0] in ("done", "error"):
                self.result = (ev[0], ev[1])
            elif ev[0] == "end" and not self.result:
                self.result = ("done", "Finished.")

    def action(self, act):
        if self.result and act in ("accept", "back"):
            if self.result[0] == "done":
                toast(self.result[1])
            pop()

    def draw(self):
        self.pump()
        draw_background()
        top = header(self.title, "Please wait..." if not self.result else "Finished", "windows")
        card = pygame.Rect(S(48), top, W - S(96), S(190))
        tile(card)
        c = (card.x + S(70), card.centery)
        if not self.result:
            spinner(c, S(30), ACCENT)
        else:
            badge(c, S(30), SUCCESS if self.result[0] == "done" else DANGER,
                  "check" if self.result[0] == "done" else "cross")
        x = card.x + S(130)
        msg = self.result[1] if self.result else self.status
        draw_wrapped(msg, "title", FG, x, card.y + S(36), card.w - S(170))
        el = int(time.time() - self.started)
        if not self.result:
            pct = "" if self.frac is None else f"{int(self.frac * 100)}%   "
            text(f"{pct}{el // 60}:{el % 60:02d}", "body", MUTED, (x, card.bottom - S(78)))
            progress_bar(pygame.Rect(x, card.bottom - S(42), card.w - S(170), S(10)), self.frac)
        log_r = pygame.Rect(S(48), card.bottom + S(24), W - S(96), H - card.bottom - S(24) - S(54) - S(24))
        pygame.draw.rect(screen, FIELD, log_r, border_radius=S(14))
        lh = FONTS["small"].get_height() + S(4)
        n = max(0, (log_r.h - S(32)) // lh)
        for i, line in enumerate(self.lines[-n:] if n else []):
            text(fit(line, "small", log_r.w - S(40)), "small", TEXT_SOFT, (log_r.x + S(20), log_r.y + S(16) + i * lh))
        if not self.lines:
            text("Output appears here.", "small", TEXT_FAINT, (log_r.x + S(20), log_r.y + S(16)))
        footer([("A", "OK")] if self.result else [], "" if self.result else "Working... don't turn the system off")


class Help(Screen):
    TEXT = [
        ("Launcher", "A Windows game in a folder needs an autorun.cmd that names its .exe, and a folder name "
                     "ending in .pc. \"Choose the .exe to start\" writes both."),
        ("Bottle", "Batocera gives every Windows game its own Wine bottle (a small Windows install) in "
                   "/userdata/system/wine-bottles/windows/<runner>/. It is made the first time the game starts. "
                   "Settings, installed components and many saves live there."),
        ("Components", "Visual C++, DirectX parts, .NET and more, installed into one game's bottle with "
                       "winetricks. Visual C++ 2015-2022 is unpacked directly: its installer fails in Wine 11. "
                       "Back the bottle up first."),
        ("Runner", "The Wine version a game runs with (wine-tkg by default, wine-proton, or one added with "
                   "Custom Wine). Each runner keeps its own bottle for the game."),
        (".wsquashfs", "A whole game packed into one compressed, read-only file. Smaller, tidier, and the "
                       "game files can't be changed by accident."),
        ("Nothing outside /userdata", "This app never changes Batocera's system files or saves the overlay."),
    ]

    def action(self, act):
        if act in ("back", "accept"):
            pop()

    def draw(self):
        draw_background()
        top = header("Help", "How Windows games work on Batocera", "help")
        colw = (W - S(96) - S(20)) // 2
        for i, (h, body) in enumerate(self.TEXT):
            col, row = i % 2, i // 2
            r = pygame.Rect(S(48) + col * (colw + S(20)), top + row * S(150), colw, S(134))
            tile(r)
            text(h, "tile", FG, (r.x + S(22), r.y + S(18)))
            draw_wrapped(body, "small", MUTED, r.x + S(22), r.y + S(52), r.w - S(44), gap=3)
        footer([("B", "Back")])


def external(fn):
    """Run a Wine window: our full-screen window steps aside until it closes."""
    pygame.display.quit()
    try:
        fn()
    finally:
        pygame.display.init()
        init_display()


# ------------------------------------------------------------------ main loop

KEYS = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
        pygame.K_RETURN: "accept", pygame.K_KP_ENTER: "accept", pygame.K_ESCAPE: "back",
        pygame.K_BACKSPACE: "back", pygame.K_x: "x", pygame.K_y: "y", pygame.K_PAGEUP: "lb",
        pygame.K_PAGEDOWN: "rb", pygame.K_SPACE: "start"}
JOYSTICKS: list = []  # kept open, or pygame sends no events for them
BUTTONS = {0: "accept", 1: "back", 2: "x", 3: "y", 4: "lb", 5: "rb", 7: "start"}


def main():
    global PAD
    pygame.init()
    load_theme()
    init_display()
    pygame.key.set_repeat(400, 80)
    pygame.joystick.init()
    JOYSTICKS[:] = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
    PAD = os.environ.get("WGT_PAD") or pad_style()
    push(Home())
    shot = os.environ.get("WGT_SHOT")
    if shot:
        for act in filter(None, os.environ.get("WGT_KEYS", "").split(",")):
            STACK[-1].action(act)
            if isinstance(STACK[-1], Job):
                deadline = time.time() + 30
                while not STACK[-1].result and time.time() < deadline:
                    STACK[-1].pump()
                    time.sleep(0.05)
        STACK[-1].draw()
        draw_toast()
        pygame.image.save(screen, shot)
        return
    clock = pygame.time.Clock()
    axis_state = {}
    held = {"dir": None, "since": 0.0, "last": 0.0}
    while True:
        acts = []
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return
            if e.type == pygame.KEYDOWN and e.key in KEYS:
                acts.append(KEYS[e.key])
            elif e.type == pygame.JOYBUTTONDOWN and e.button in BUTTONS:
                acts.append(BUTTONS[e.button])
            elif e.type == pygame.JOYHATMOTION:
                hx, hy = e.value
                d = "left" if hx < 0 else "right" if hx > 0 else "up" if hy > 0 else "down" if hy < 0 else None
                held.update(dir=d, since=time.time(), last=time.time())
                if d:
                    acts.append(d)
            elif e.type == pygame.JOYAXISMOTION and e.axis in (0, 1):
                v = e.value
                d = None
                if abs(v) > 0.6:
                    d = ("left" if v < 0 else "right") if e.axis == 0 else ("up" if v < 0 else "down")
                if axis_state.get(e.axis) != d:
                    axis_state[e.axis] = d
                    held.update(dir=d, since=time.time(), last=time.time())
                    if d:
                        acts.append(d)
            elif e.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                JOYSTICKS[:] = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
                PAD = pad_style()
        # hold a direction to keep moving
        now = time.time()
        if held["dir"] and now - held["since"] > 0.4 and now - held["last"] > 0.08:
            held["last"] = now
            acts.append(held["dir"])
        for a in acts:
            STACK[-1].action(a)
        STACK[-1].draw()
        draw_toast()
        pygame.display.flip()
        clock.tick(30)


if __name__ == "__main__":
    main()
