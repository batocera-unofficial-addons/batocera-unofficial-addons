#!/usr/bin/env python3
"""Recomp Settings: choose whether recomps installed in RecompLauncher are also
added to the console they came from. Opened from F1 > Applications, where a
controller may not reach it, so everything needed to leave is on screen (Exit).
Follows the BUA app's theme.

Testing: RECOMP_SHOT=<file.png> draws one frame and exits, RECOMP_SIZE=1080x1920
sets its size, RECOMP_KEYS=down,accept presses buttons first.
"""
from __future__ import annotations

import colorsys
import math
import os
import sys
import threading
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recomp_sync as core  # noqa: E402

# The BUA app's palette, tinted by the theme picked there
COLORS = {"BG": (10, 13, 18), "BG_TOP": (16, 22, 32), "CARD": (27, 35, 45), "CARD_HI": (36, 48, 62),
          "FG": (236, 242, 248), "MUTED": (139, 152, 166), "FAINT": (92, 108, 126),
          "FOOTER": (6, 8, 12), "LINE": (34, 45, 58), "TRACK": (62, 78, 96)}
THEMES = {"blue": (58, 166, 255), "green": (46, 204, 113), "red": (235, 77, 75), "orange": (255, 140, 40),
          "pink": (255, 92, 170), "purple": (155, 100, 255), "yellow": (250, 204, 50),
          "gray": (150, 158, 168), "white": (240, 242, 246)}
ACCENT = THEMES["blue"]


def load_theme() -> None:
    global ACCENT
    try:
        with open("/userdata/system/add-ons/bua_theme.txt") as f:
            name = f.read().strip()
    except OSError:
        name = "blue"
    if name not in THEMES or name == "blue":
        return
    ACCENT = THEMES[name]
    hue = colorsys.rgb_to_hsv(*(c / 255 for c in ACCENT))[0]
    sat = 0.0 if name in ("gray", "white") else 1.0
    for k, rgb in COLORS.items():
        _h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        COLORS[k] = tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue, s * sat, v))


class App:
    def __init__(self):
        pygame.init()
        load_theme()
        if os.environ.get("RECOMP_SHOT"):
            size = tuple(int(n) for n in os.environ.get("RECOMP_SIZE", "1280x720").split("x"))
            self.screen = pygame.Surface(size)
        else:
            info = pygame.display.Info()
            size = (info.current_w, info.current_h)
            self.screen = pygame.display.set_mode(size)
            pygame.display.set_caption("Recomp Settings")
        self.w, self.h = size
        self.scale = max(0.6, min(self.w / 1280, self.h / 720) if self.w >= self.h else self.w / 800)
        f = lambda n, b=False: pygame.font.SysFont("DejaVu Sans", self.s(n), bold=b)  # noqa: E731
        self.fonts = {"hero": f(28, True), "title": f(19, True), "body": f(16), "small": f(14)}
        self.sel, self.scroll = 0, 0.0   # scroll: in rows, and parts of one while dragging
        self.top, self.row_h, self.shown = 0, 1, 1.0   # the list, as last drawn
        self.drag = None   # finger or mouse button down: [where, scroll then, row under it, moved]
        self.busy, self.message = False, ""
        self.rects: list = []
        self.exit_rect = pygame.Rect(0, 0, 0, 0)
        self.closing = False
        self.conf = core.settings()
        self.systems: dict = {}
        self.counts: dict = {}
        self.work(self.look)

    def s(self, n: float) -> int:
        return int(round(n * self.scale))

    # -------------------------------------------------------------- work off the UI thread

    def work(self, fn, message="") -> None:
        self.busy, self.message = True, message

        def run():
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - shown to the player
                self.message = f"Something went wrong: {e}"
            self.busy = False
        threading.Thread(target=run, daemon=False).start()

    def look(self) -> None:
        self.systems = core.es_systems(False)
        counts: dict = {}
        for g in core.installed_games() or []:
            counts[g["origin"]] = counts.get(g["origin"], 0) + 1
        self.counts = counts

    def apply(self) -> None:
        changed = core.locked_sync()
        self.look()
        if changed:
            core.reload_es(in_use=True)
        self.message = ("Done. EmulationStation restarts when you close this." if core.restart_waiting() else
                        "Done. Your game lists are updating." if changed else "Everything is up to date.")

    # -------------------------------------------------------------- rows

    def rows(self) -> list:
        on, off = self.conf["console_sync"], self.conf["off"]
        total = sum(n for o, n in self.counts.items() if o in core.CONSOLES)
        rows = [("main", "Add recomps to their console",
                 "On: a recomp you download also shows up in the system it came from." if not on else
                 f"On. {total} installed recomp{'s' if total != 1 else ''} from a console.", on, True),
                ("sync", "Sync now", "Check RecompLauncher's library and update the lists.", None, True)]
        for oid, (system, name) in core.CONSOLES.items():
            here = system in self.systems
            n = self.counts.get(oid, 0)
            sub = f"{n} installed recomp{'s' if n != 1 else ''}" if here else "Not set up on this Batocera"
            rows.append((oid, name, sub, oid not in off, on and here))
        return rows

    def press(self, act: str) -> bool:
        """False closes the app."""
        rows = self.rows()
        if act == "back":
            self.closing = True   # while it's working: closes as soon as that's done
            return self.busy
        if act in ("up", "down"):
            self.sel = (self.sel + (1 if act == "down" else -1)) % len(rows)
        elif act in ("pgup", "pgdn"):
            self.sel = max(0, min(len(rows) - 1, self.sel + (6 if act == "pgdn" else -6)))
        elif act == "accept" and not self.busy:
            kind, name, _sub, _on, usable = rows[self.sel]
            if not usable:
                self.message = ("Turn on \"Add recomps to their console\" first." if not self.conf["console_sync"]
                                else f"{name} isn't set up on this Batocera, so its recomps stay in Recomp.")
                return True
            if kind == "main":
                self.conf["console_sync"] = not self.conf["console_sync"]
            elif kind != "sync":
                off = self.conf["off"]
                off.remove(kind) if kind in off else off.append(kind)
            if kind != "sync":
                core.save_settings(self.conf)
            self.work(self.apply, "Updating...")
        return True

    # -------------------------------------------------------------- finger or mouse on the list

    def touch(self, e) -> str:
        """Drags the list. Returns "accept" for a tap on a row, which it selects."""
        if e.type == pygame.MOUSEBUTTONDOWN:
            row = next((i for r, i in self.rects if r.collidepoint(e.pos)), None)
            self.drag = [e.pos[1], self.scroll, row, False] if 0 <= e.pos[1] - self.top < self.shown * self.row_h else None
        elif self.drag and e.type == pygame.MOUSEMOTION:
            moved = self.drag[0] - e.pos[1]
            if self.drag[3] or abs(moved) > self.s(12):
                self.drag[3] = True
                self.scroll = max(0.0, min(len(self.rows()) - self.shown, self.drag[1] + moved / self.row_h))
                # The selected row stays in view, as draw() needs it
                self.sel = max(math.ceil(self.scroll), min(self.sel, math.floor(self.scroll + self.shown - 1)))
        elif self.drag and e.type == pygame.MOUSEBUTTONUP:
            row, moved = self.drag[2:]
            self.drag = None
            if row is not None and not moved:
                self.sel = row
                return "accept"
        return ""

    # -------------------------------------------------------------- drawing

    def text(self, s, font, color, pos, width=0) -> None:
        f = self.fonts[font]
        if width and f.size(s)[0] > width:
            while s and f.size(s + "…")[0] > width:
                s = s[:-1]
            s += "…"
        self.screen.blit(f.render(s, True, color), pos)

    def draw(self) -> None:
        S, C, scr = self.s, COLORS, self.screen
        for y in range(0, self.h, 4):
            t = y / self.h
            pygame.draw.rect(scr, tuple(int(a + (b - a) * t) for a, b in zip(C["BG_TOP"], C["BG"])), (0, y, self.w, 4))
        left, width = S(40), self.w - S(80)
        self.exit_rect = b = pygame.Rect(left + width - S(120), S(24), S(120), S(52))
        pygame.draw.rect(scr, C["CARD_HI"], b, border_radius=S(12))
        pygame.draw.rect(scr, ACCENT, b, width=max(2, S(2)), border_radius=S(12))
        tw, th = self.fonts["title"].size("Exit")
        self.text("Exit", "title", C["FG"], (b.centerx - tw // 2, b.centery - th // 2))
        self.text("Recomp Settings", "hero", C["FG"], (left, S(24)), width - S(140))
        self.text("RecompLauncher games in EmulationStation", "small", C["MUTED"], (left, S(62)), width - S(140))
        top, foot = S(96), self.h - S(52)
        rows, rh = self.rows(), S(66)
        shown = max(1.0, (foot - top) / rh)
        self.top, self.row_h, self.shown = top, rh, shown
        self.scroll = max(min(self.scroll, self.sel), self.sel - shown + 1, 0)
        scr.set_clip((0, top, self.w, foot - top))
        self.rects = []
        for i in range(int(self.scroll), min(len(rows), math.ceil(self.scroll + shown))):
            _kind, name, sub, on, usable = rows[i]
            r = pygame.Rect(left, top + round((i - self.scroll) * rh), width, rh - S(10))
            self.rects.append((r, i))
            sel = i == self.sel
            pygame.draw.rect(scr, C["CARD_HI"] if sel else C["CARD"], r, border_radius=S(12))
            if sel:
                pygame.draw.rect(scr, ACCENT, r, width=max(2, S(2)), border_radius=S(12))
            tw = r.w - S(120)
            self.text(name, "title", C["FG"] if usable else C["FAINT"], (r.x + S(18), r.y + S(7)), tw)
            self.text(sub, "small", C["MUTED"] if usable else C["FAINT"], (r.x + S(18), r.y + S(32)), tw)
            if on is not None:
                lit = on and usable
                t = pygame.Rect(0, 0, S(52), S(28))
                t.midright = (r.right - S(18), r.centery)
                pygame.draw.rect(scr, ACCENT if lit else C["TRACK"], t, border_radius=t.h // 2)
                pygame.draw.circle(scr, (255, 255, 255) if usable else C["MUTED"],
                                   (t.right - t.h // 2 if lit else t.x + t.h // 2, t.centery), t.h // 2 - S(4))
        scr.set_clip(None)
        if len(rows) > shown:
            bar = pygame.Rect(self.w - S(24), top, S(5), foot - top - S(10))
            pygame.draw.rect(scr, C["LINE"], bar, border_radius=S(3))
            knob = pygame.Rect(bar.x, bar.y + int(bar.h * self.scroll / len(rows)), bar.w, int(bar.h * shown / len(rows)))
            pygame.draw.rect(scr, C["TRACK"], knob, border_radius=S(3))
        pygame.draw.rect(scr, C["FOOTER"], (0, foot, self.w, self.h - foot))
        hint = "A / Enter: change     B / Esc: close"
        hw = self.fonts["small"].size(hint)[0]
        self.text(hint, "small", C["MUTED"], (self.w - S(40) - hw, foot + S(16)))
        msg = ("Closing when this is done" if self.closing else self.message) + ("." * (int(time.time() * 2) % 3) if self.busy and (self.closing or self.message) else "")
        self.text(msg, "small", ACCENT, (left, foot + S(16)), max(S(60), width - hw - S(20)))

    # -------------------------------------------------------------- loop

    def run(self) -> None:
        shot = os.environ.get("RECOMP_SHOT")
        if shot:
            for act in ["", *os.environ.get("RECOMP_KEYS", "").split(",")]:
                self.press(act)
                while self.busy:
                    time.sleep(0.05)
            self.draw()
            pygame.image.save(self.screen, shot)
            return
        keys = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_RETURN: "accept", pygame.K_KP_ENTER: "accept",
                pygame.K_SPACE: "accept", pygame.K_ESCAPE: "back", pygame.K_BACKSPACE: "back",
                pygame.K_PAGEUP: "pgup", pygame.K_PAGEDOWN: "pgdn"}
        CB = {pygame.CONTROLLER_BUTTON_A: "accept", pygame.CONTROLLER_BUTTON_B: "back",
              pygame.CONTROLLER_BUTTON_DPAD_UP: "up", pygame.CONTROLLER_BUTTON_DPAD_DOWN: "down",
              pygame.CONTROLLER_BUTTON_LEFTSHOULDER: "pgup", pygame.CONTROLLER_BUTTON_RIGHTSHOULDER: "pgdn"}
        from pygame._sdl2 import controller
        controller.init()
        pads: dict = {}

        def find_pads():
            pads.clear()
            for i in range(pygame.joystick.get_count()):
                if controller.is_controller(i):
                    pads[i] = controller.Controller(i)
        find_pads()
        pygame.key.set_repeat(400, 90)
        clock, held, since = pygame.time.Clock(), None, 0.0
        opened = time.time()
        while True:
            acts = []
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    acts.append("back")
                elif e.type == pygame.KEYDOWN and e.key in keys:
                    acts.append(keys[e.key])
                elif e.type == pygame.CONTROLLERBUTTONDOWN and e.button in CB:
                    # The press that opened this app must not flip a switch
                    if time.time() - opened > 0.5:
                        acts.append(CB[e.button])
                        held, since = CB[e.button], time.time() + 0.4
                elif e.type == pygame.CONTROLLERBUTTONUP:
                    held = None
                elif e.type == pygame.CONTROLLERAXISMOTION and e.axis == pygame.CONTROLLER_AXIS_LEFTY:
                    d = "up" if e.value < -20000 else "down" if e.value > 20000 else None
                    if d and d != held:
                        acts.append(d)
                        held, since = d, time.time() + 0.4
                    elif not d and held in ("up", "down"):
                        held = None
                elif e.type in (pygame.CONTROLLERDEVICEADDED, pygame.CONTROLLERDEVICEREMOVED):
                    find_pads()
                elif e.type == pygame.MOUSEWHEEL:
                    acts.append("up" if e.y > 0 else "down")
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.exit_rect.collidepoint(e.pos):
                    acts.append("back")
                elif e.type == pygame.MOUSEMOTION or \
                        e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and e.button == 1:
                    if self.touch(e):
                        self.press("accept")   # now: a later event may move the selection
            if held in ("up", "down", "pgup", "pgdn") and time.time() > since:
                acts.append(held)
                since = time.time() + 0.09
            if self.closing and not self.busy:
                acts.append("back")
            for a in acts:
                if not self.press(a):
                    pygame.quit()
                    if core.restart_waiting():
                        core.reload_es()
                    return
            self.draw()
            pygame.display.flip()
            clock.tick(30)


if __name__ == "__main__":
    App().run()
