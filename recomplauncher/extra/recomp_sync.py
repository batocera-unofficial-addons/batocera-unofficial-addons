#!/usr/bin/env python3
"""Keeps EmulationStation in step with the recomps installed in RecompLauncher.

Every installed recomp gets a launcher in the Recomp system. With "Add recomps
to their console" on (Recomp Settings), it also gets one in the console the game
came from: a PlayStation recomp in psx, a GameCube one in gamecube, and so on.

How a recomp runs from a console's list:
  - its launcher is a .recomp file, a small script only this add-on makes
  - an es_systems file adds .recomp, and the "sh" emulator that runs scripts,
    to what that console already has
  - a per-game setting in batocera.conf picks "sh" for that one file, so the
    console's own ROMs start exactly as before

Usage:
  recomp_sync.py            sync once
  recomp_sync.py --watch    sync every few seconds (while RecompLauncher is open)
  recomp_sync.py --boot     refresh the es_systems files (a Batocera update can
                            change what a console accepts)
  recomp_sync.py --remove   take out everything this add-on added to ES
"""
from __future__ import annotations

import copy
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

ROOT = os.environ.get("RECOMP_ROOT", "")  # testing: every path under this folder
APP_DIR = ROOT + "/userdata/system/add-ons/recomplauncher"
DATA_DIR = ROOT + "/userdata/system/.local/share/com.recomplauncher.app"
ES_USER = ROOT + "/userdata/system/configs/emulationstation"
ES_SYSTEM = ROOT + "/usr/share/emulationstation"
BATOCERA_CONF = ROOT + "/userdata/system/batocera.conf"
RECOMP_ROMS = ROOT + "/userdata/roms/recomp"
SETTINGS = APP_DIR + "/settings.json"
STATE = APP_DIR + "/entries.json"
MEDIA = APP_DIR + "/media"
RESTART = APP_DIR + "/.restart-es"  # there while ES still has to restart
RUN_APP = "/userdata/system/add-ons/recomplauncher/run-app.sh"
STOP_APP = "/userdata/system/add-ons/recomplauncher/stop-app.sh"
ES_API = "http://127.0.0.1:1234"
WATCH_DELAY = 10

RECOMP = "recomp"
EXT = ".recomp"
APP_MARK = "# recomp-app: "
BOX_MARK = "# recomp-box:"
CFG_PREFIX = "es_systems_zz_recomp_"

# RecompLauncher's console ids -> (Batocera system, name shown in Recomp Settings)
CONSOLES = {
    "nes": ("nes", "NES"), "snes": ("snes", "Super Nintendo"), "n64": ("n64", "Nintendo 64"),
    "gc": ("gamecube", "GameCube"), "wii": ("wii", "Wii"), "wiiu": ("wiiu", "Wii U"),
    "switch": ("switch", "Switch"), "switch2": ("switch2", "Switch 2"),
    "gb": ("gb", "Game Boy"), "gbc": ("gbc", "Game Boy Color"), "gba": ("gba", "Game Boy Advance"),
    "ds": ("nds", "Nintendo DS"), "3ds": ("3ds", "Nintendo 3DS"), "vb": ("virtualboy", "Virtual Boy"),
    "ps1": ("psx", "PlayStation"), "ps2": ("ps2", "PlayStation 2"), "ps3": ("ps3", "PlayStation 3"),
    "ps4": ("ps4", "PlayStation 4"), "ps5": ("ps5", "PlayStation 5"), "psp": ("psp", "PSP"),
    "vita": ("psvita", "PS Vita"),
    "xbox": ("xbox", "Xbox"), "x360": ("xbox360", "Xbox 360"),
    "genesis": ("megadrive", "Genesis / Mega Drive"), "s32x": ("sega32x", "Sega 32X"),
    "saturn": ("saturn", "Saturn"), "dc": ("dreamcast", "Dreamcast"), "gg": ("gamegear", "Game Gear"),
    "arcade": ("mame", "Arcade"), "cdi": ("cdi", "Philips CD-i"), "amiga": ("amiga500", "Amiga"),
    "atari2600": ("atari2600", "Atari 2600"), "pce": ("pcengine", "TurboGrafx-16 / PC Engine"),
}


def log(msg: str) -> None:
    print(msg, flush=True)


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_file(path: str, text: str, mode: int = 0o644) -> bool:
    """Write a file whole (never half), only when it changes. True when it did."""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            if f.read() == text:
                return False
    except (OSError, UnicodeDecodeError):
        pass
    tmp = path + ".recomp-tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    try:
        os.chmod(tmp, mode)
    except OSError:
        pass  # network shares
    os.replace(tmp, path)
    return True


# ------------------------------------------------------------------ settings

def settings() -> dict:
    s = load_json(SETTINGS, {})
    s = s if isinstance(s, dict) else {}
    s.setdefault("console_sync", False)
    s.setdefault("off", [])  # consoles the player left out, by RecompLauncher id
    return s


def save_settings(s: dict) -> None:
    write_file(SETTINGS, json.dumps(s, indent=2) + "\n")


def box_id() -> str:
    """This machine's id. ROM folders can be on a share several boxes use, so
    each launcher lists the boxes that want it."""
    path = APP_DIR + "/box.id"
    try:
        with open(path) as f:
            found = f.read().strip()
            if re.fullmatch(r"[0-9a-f]{12}", found):
                return found
    except OSError:
        pass
    new = uuid.uuid4().hex[:12]
    write_file(path, new)
    return new


# ------------------------------------------------------------------ RecompLauncher's library

def installed_games():
    """The games to list, or None when the library can't be read (nothing is
    changed then: a file caught mid-write must not remove every launcher)."""
    path = DATA_DIR + "/library.json"
    if not os.path.exists(path):
        return []
    lib = load_json(path)
    if not isinstance(lib, dict) or not isinstance(lib.get("installed"), dict):
        return None
    catalog = load_json(DATA_DIR + "/cache/pc-catalog.json", {}) or {}
    apps = {a["id"]: a for a in catalog.get("apps") or [] if isinstance(a, dict) and a.get("id")}
    replaced = catalog.get("replaced") or {}

    out = []
    for rid, inst in lib["installed"].items():
        if not isinstance(inst, dict):
            continue
        entry = apps.get(rid) or apps.get(replaced.get(rid, "")) or {}
        own = load_json(os.path.join(str(inst.get("path") or "/nonexistent"), "recomplauncher.json"), {})
        own = own if isinstance(own, dict) else {}
        own_game = own.get("game") if isinstance(own.get("game"), dict) else {}
        origin = entry.get("origin") or own.get("console") or own_game.get("console") or ""
        base = {
            "key": rid, "origin": origin,
            "project": entry.get("name") or inst.get("name") or rid,
            "game": entry.get("game") or inst.get("game") or "",
            "info": entry,
        }
        parts = [dict(base, key=f"{rid}--{g['id']}", origin=g.get("origin") or g.get("console") or origin,
                      project=g.get("name") or g["id"], game=g.get("name") or "",
                      info={**{k: entry.get(k) for k in ("author", "blurb", "cover", "logo", "hero")},
                            **{k: v for k, v in g.items() if v}})
                 for g in ready_parts(inst, own.get("games") or entry.get("games") or [])]
        out += parts or [base]
    return out


def ready_parts(inst: dict, games) -> list:
    """A recomp can carry several games. Those the player gave files for (or has
    played) are listed on their own; the rest would only open an error."""
    games = [g for g in games if isinstance(g, dict) and g.get("id") and not g.get("edition_of")]
    if len(games) < 2:
        return []
    picked, played = inst.get("setup_inputs") or {}, inst.get("games") or {}
    return [g for g in games
            if g["id"] in played or (g.get("inputs") and all(i in picked for i in g["inputs"]))]


# ------------------------------------------------------------------ EmulationStation's systems

def cfg_files(folder: str) -> list[str]:
    """es_systems_*.cfg in the order ES applies them: the folder's own order,
    not alphabetical (os.listdir and ES both use readdir)."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names if n.startswith("es_systems_") and n.endswith(".cfg")]


_parsed: dict = {}  # path -> (mtime, size, systems): some boxes have 200 of these files


def systems_in(path: str) -> list:
    """The <system> entries of a file. Shared copies: never change them."""
    try:
        st = os.stat(path)
        known = _parsed.get(path)
        if not known or known[:2] != (st.st_mtime_ns, st.st_size):
            known = _parsed[path] = (st.st_mtime_ns, st.st_size, ET.parse(path).getroot().findall("system"))
        return known[2]
    except (OSError, ET.ParseError):
        return []


def es_systems(with_ours: bool, only: str = "") -> dict:
    """Every system (or one) as ES ends up seeing it
    (SystemData::loadAdditionnalConfig: a later file replaces the tags it has,
    and keeps the others)."""
    base = next((p for p in (ES_USER + "/es_systems_custom.cfg", ES_USER + "/es_systems.cfg",
                             ES_SYSTEM + "/es_systems.cfg") if os.path.exists(p)), "")
    found: dict = {}
    for path in [base] + cfg_files(ES_USER) + cfg_files(ES_SYSTEM):
        if not with_ours and os.path.basename(path).startswith(CFG_PREFIX):
            continue
        for s in systems_in(path):
            name = s.findtext("name")
            if not name or (only and name != only):
                continue
            if name not in found:
                found[name] = ET.Element("system")
                found[name].extend(list(s))
                continue
            if path == base:
                continue
            for child in s:
                if child.tag == "name":
                    continue
                for old in found[name].findall(child.tag):
                    found[name].remove(old)
                if child.tag == "emulators" or (child.text or "").strip():
                    found[name].append(child)
    return found


def accepts_recomps(system) -> bool:
    return (system is not None and EXT in (system.findtext("extension") or "").split()
            and any(e.get("name") == "sh" for e in system.iter("emulator")))


def our_cfgs(name: str) -> list[str]:
    pattern = re.compile(re.escape(CFG_PREFIX + name) + r"(\.\d+)?\.cfg")
    return [p for p in cfg_files(ES_USER) if pattern.fullmatch(os.path.basename(p))]


def add_to_system(name: str, system) -> tuple[bool, bool]:
    """Make a console accept .recomp files. (works, changed)"""
    node = ET.Element("system")
    ET.SubElement(node, "name").text = name
    exts = (system.findtext("extension") or "").split()
    ET.SubElement(node, "extension").text = " ".join(exts + [EXT])
    emulators = system.find("emulators")
    emulators = copy.deepcopy(emulators) if emulators is not None else ET.Element("emulators")
    if not any(e.get("name") == "sh" for e in emulators):
        sh = ET.SubElement(emulators, "emulator", name="sh")
        ET.SubElement(ET.SubElement(sh, "cores"), "core").text = "sh"
    node.append(emulators)
    root = ET.Element("systemList")
    root.append(node)
    ET.indent(root)
    text = ('<?xml version="1.0"?>\n<!-- Made by the RecompLauncher add-on: what this system already has, plus '
            '.recomp files.\n     Rewritten at boot; turn it off in Recomp Settings. -->\n'
            + ET.tostring(root, encoding="unicode") + "\n")

    current = our_cfgs(name)
    if len(current) == 1:
        changed = write_file(current[0], text)
        if accepts_recomps(es_systems(True, name).get(name)):
            return True, changed
    # Another add-on's file for this system comes after ours in the folder and
    # undoes it. The order follows the file name, so try other names.
    for old in current:
        os.remove(old)
    for n in range(40):
        path = f"{ES_USER}/{CFG_PREFIX}{name}{f'.{n}' if n else ''}.cfg"
        write_file(path, text)
        if accepts_recomps(es_systems(True, name).get(name)):
            return True, True
        os.remove(path)
    return False, bool(current)


def drop_from_system(name: str) -> bool:
    files = our_cfgs(name)
    for path in files:
        os.remove(path)
    return bool(files)


# ------------------------------------------------------------------ batocera.conf

def conf_key(system: str, file: str) -> str:
    # The same rule as ES's FileData::getConfigurationName
    return f'{system}["{file.replace("=", "").replace("#", "")}"]'


def update_conf(add: list, remove: list) -> None:
    """add/remove: (system, file) of console launchers."""
    if not add and not remove:
        return
    try:
        with open(BATOCERA_CONF, encoding="utf-8", errors="surrogateescape", newline="") as f:
            lines = f.read().split("\n")
    except OSError:
        return
    gone = tuple(conf_key(*e) + "." for e in remove)
    if gone:
        lines = [x for x in lines if not x.startswith(gone)]
    while lines and not lines[-1].strip():
        lines.pop()
    for e in add:
        # sh runs the launcher; no bezel, or the console's would frame the recomp
        for opt, val in (("emulator", "sh"), ("core", "sh"), ("bezel", "none")):
            key = f"{conf_key(*e)}.{opt}="
            if not any(x.startswith(key) for x in lines):
                lines.append(key + val)
    tmp = BATOCERA_CONF + ".recomp-tmp"
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write("\n".join(lines) + "\n")
    shutil.copymode(BATOCERA_CONF, tmp)
    os.replace(tmp, BATOCERA_CONF)


# ------------------------------------------------------------------ gamelists

def game_block(path: str) -> re.Pattern:
    return re.compile(r"[ \t]*<game\b(?:(?!</game>).)*?<path>\s*" + re.escape(escape(path))
                      + r"\s*</path>(?:(?!</game>).)*</game>[ \t]*\r?\n?", re.S)


def edit_gamelist(folder: str, add: list, remove: list) -> None:
    """Add or take out entries as text: the rest of the player's gamelist stays
    exactly as it is. add: (file, fields); remove: file names."""
    path = folder + "/gamelist.xml"
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        text = '<?xml version="1.0"?>\n<gameList>\n</gameList>\n'
    except (OSError, UnicodeDecodeError) as e:
        log(f"{path} not changed: {e}")
        return
    if not text.strip():
        text = '<?xml version="1.0"?>\n<gameList>\n</gameList>\n'
    before = text
    for file in remove:
        text = game_block("./" + file).sub("", text)
    text = re.sub(r"<gameList\s*/>", "<gameList>\n</gameList>", text)
    new = ""
    for file, fields in add:
        if game_block("./" + file).search(text):
            continue  # the player may have edited it: leave it
        new += "\t<game>\n" + "".join(f"\t\t<{k}>{escape(v)}</{k}>\n" for k, v in [("path", "./" + file), *fields] if v)
        new += "\t</game>\n"
    if new:
        end = text.rfind("</gameList>")
        if end < 0:
            log(f"{path} not changed: it has no </gameList>")
            return
        text = text[:end] + new + text[end:]
    if text != before:
        write_file(path, text)


def clean(s) -> str:
    """Text safe in XML 1.0."""
    return re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(s or "")).strip()


def fields_for(game: dict, title: str, images: dict) -> list:
    info = game["info"]
    about = info.get("about") if isinstance(info.get("about"), dict) else {}
    date = str(about.get("released") or "")
    genres = [g for g in about.get("genres") or [] if isinstance(g, str)]
    rating = about.get("rating")
    note = f"PC recomp: {game['project']}" + (f" by {info['author']}" if info.get("author") else "") + "."
    desc = "\n\n".join(x for x in (clean(about.get("summary") or info.get("blurb")), note) if x)
    return [("name", clean(title)), ("desc", clean(desc)),
            ("image", images.get("cover", "")), ("marquee", images.get("logo", "")), ("fanart", images.get("hero", "")),
            ("rating", f"{rating / 100:.2f}" if isinstance(rating, (int, float)) and 0 < rating <= 100 else ""),
            ("releasedate", date.replace("-", "") + "T000000" if re.fullmatch(r"\d{4}-\d\d-\d\d", date) else ""),
            ("developer", clean(about.get("developer"))), ("publisher", clean(about.get("publisher"))),
            ("genre", clean(", ".join(genres)))]


# ------------------------------------------------------------------ art

def art(game: dict) -> dict:
    """The game's box art, logo and background from RecompLauncher's catalog,
    downloaded once. kind -> file in MEDIA."""
    os.makedirs(MEDIA, exist_ok=True)
    out = {}
    stem = safe_name(game["key"])
    for kind in ("cover", "logo", "hero"):
        have = next((f"{stem}-{kind}{e}" for e in (".jpg", ".png") if os.path.isfile(f"{MEDIA}/{stem}-{kind}{e}")), None)
        url = game["info"].get(kind)
        if not have and isinstance(url, str) and url.startswith("https://"):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "BUA"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read(30 * 1024 * 1024)
                ext = ".jpg" if data[:3] == b"\xff\xd8\xff" else ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else None
                if ext:
                    have = f"{stem}-{kind}{ext}"
                    with open(f"{MEDIA}/{have}", "wb") as f:
                        f.write(data)
            except Exception as e:  # noqa: BLE001 - a game without art is fine
                log(f"No {kind} for {game['project']}: {e}")
        if have:
            out[kind] = have
    return out


# ------------------------------------------------------------------ launchers

def safe_name(s: str) -> str:
    s = re.sub(r"\s*[:;/\\|]\s*", " - ", s)
    s = re.sub(r"[^A-Za-z0-9 ._()&+,!-]+", "", s)
    return re.sub(r"\s+", " ", s).strip(" .-") or "recomp"


def read_launcher(path: str) -> tuple[str, list[str]]:
    """(game key, boxes) of a launcher this add-on made, or ("", [])."""
    key, boxes = "", []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f.read(4096).split("\n"):
                if line.startswith(APP_MARK):
                    key = line[len(APP_MARK):].strip()
                elif line.startswith(BOX_MARK):
                    boxes = line[len(BOX_MARK):].split()
    except OSError:
        pass
    return key, boxes


def write_launcher(path: str, key: str, boxes: list[str]) -> bool:
    quoted = "'" + key.replace("'", "'\\''") + "'"
    text = (f"#!/bin/bash\n# Starts a recomp installed in RecompLauncher\n{APP_MARK}{key}\n"
            f"{BOX_MARK} {' '.join(boxes)}\nexec {RUN_APP} {quoted}\n")
    changed = write_file(path, text, 0o755)
    keys = json.dumps({"actions_player1": [{"trigger": ["hotkey", "start"], "type": "exec",
                                            "target": STOP_APP, "description": "Close game"}]}, indent=4) + "\n"
    write_file(path + ".keys", keys)
    return changed


def pick_file(folder: str, title: str, ext: str, key: str, taken: set) -> str:
    base, n = safe_name(title), 1
    while True:
        file = base + (f" {n}" if n > 1 else "") + ext
        path = f"{folder}/{file}"
        if file not in taken and (not os.path.lexists(path) or read_launcher(path)[0] == key):
            return file
        n += 1


# ------------------------------------------------------------------ sync

def wanted_entries(games: list, conf: dict, systems: dict) -> dict:
    """(system, key) -> {game, title, folder, ext}"""
    want = {}
    for g in games:
        want[(RECOMP, g["key"])] = {"game": g, "title": g["project"], "folder": RECOMP_ROMS, "ext": ".sh"}
    if not conf["console_sync"]:
        return want
    names: dict = {}
    here = []
    for g in games:
        name = CONSOLES.get(g["origin"], ("",))[0]
        if not name or g["origin"] in conf["off"] or name not in systems:
            continue
        folder = (systems[name].findtext("path") or "").strip().rstrip("/")
        if not folder.startswith("/"):
            continue
        # The game's own title, unless one recomp covers a list of them
        title = g["game"] if g["game"] and ";" not in g["game"] and " / " not in g["game"] else g["project"]
        here.append((name, g, title, ROOT + folder))
        names[(name, title.lower())] = names.get((name, title.lower()), 0) + 1
    for name, g, title, folder in here:
        # Two recomps of one game: say which is which
        tag = "Recomp" if names[(name, title.lower())] == 1 or title == g["project"] else g["project"]
        want[(name, g["key"])] = {"game": g, "title": f"{title} ({tag})", "folder": folder, "ext": EXT}
    return want


def sync(remove_all: bool = False) -> bool:
    """One pass. True when ES has something to reload."""
    os.makedirs(APP_DIR, exist_ok=True)
    games = [] if remove_all else installed_games()
    if games is None:
        log("RecompLauncher's library couldn't be read; nothing changed")
        return False
    conf, me = settings(), box_id()
    state = load_json(STATE, {})
    state = state if isinstance(state, dict) else {}
    old = {(e["system"], e["key"]): e for e in state.get("entries", [])}
    need_systems = conf["console_sync"] and not remove_all and any(g["origin"] in CONSOLES for g in games)
    systems = es_systems(False) if need_systems else {}
    want = {} if remove_all else wanted_entries(games, conf, systems)
    changed = False

    # Consoles first: one that can't take .recomp files gets no launchers
    for name in sorted({s for s, _ in want if s != RECOMP}):
        works, touched = add_to_system(name, systems[name])
        changed |= touched
        if not works:
            log(f"{name}: another add-on's settings keep it from listing recomps; they stay in Recomp")
            want = {k: v for k, v in want.items() if k[0] != name}

    adds: dict = {}      # folder -> [(file, fields)]
    removes: dict = {}   # folder -> [file]
    conf_add, conf_remove, entries = [], [], []

    for ident, e in old.items():
        if ident in want:
            continue
        path = f"{e['folder']}/{e['file']}"
        key, boxes = read_launcher(path)
        conf_remove += [(e["system"], e["file"])] if e["system"] != RECOMP else []
        changed = True
        if key and key != e["key"]:
            continue  # not ours any more
        others = [b for b in boxes if b != me]
        if key and others:
            write_launcher(path, key, others)  # another box on this share still lists it
            continue
        for p in (path, path + ".keys", *(f"{e['folder']}/images/{i}" for i in e.get("images", []))):
            if os.path.lexists(p):
                os.remove(p)
        removes.setdefault(e["folder"], []).append(e["file"])
        log(f"Removed from {e['system']}: {e['file']}")

    taken: dict = {}
    for ident in want:
        if ident in old:
            taken.setdefault(old[ident]["folder"], set()).add(old[ident]["file"])
    for (system, key), w in sorted(want.items()):
        folder, prev = w["folder"], old.get((system, key))
        prev = prev if prev and prev["folder"] == folder else None
        used = taken.setdefault(folder, set())
        try:
            os.makedirs(folder + "/images", exist_ok=True)
            file = prev["file"] if prev else pick_file(folder, w["title"], w["ext"], key, used)
            used.add(file)
            path = f"{folder}/{file}"
            boxes = read_launcher(path)[1]
            fresh = not prev or not os.path.exists(path)
            if me not in boxes or fresh:
                write_launcher(path, key, sorted({*boxes, me}))
                changed = True
            images = prev.get("images", []) if prev else []
            if fresh:
                rel = {}
                for kind, src in art(w["game"]).items():
                    name = "recomp-" + src
                    if not os.path.isfile(f"{folder}/images/{name}"):
                        shutil.copyfile(f"{MEDIA}/{src}", f"{folder}/images/{name}")
                    rel[kind] = "./images/" + name
                images = [os.path.basename(v) for v in rel.values()]
                adds.setdefault(folder, []).append((file, fields_for(w["game"], w["title"], rel)))
                log(f"Added to {system}: {w['title']}")
        except OSError as err:
            log(f"{w['title']} not added to {system}: {err}")
            continue
        if system != RECOMP:
            conf_add.append((system, file))
        entries.append({"system": system, "key": key, "folder": folder, "file": file, "images": images})

    known = {(e["system"], e["file"]) for e in old.values()}
    new = [e for e in conf_add if e not in known]
    update_conf(new, conf_remove)
    # Some consoles' commands take the emulator from ES (%EMULATOR%), and ES
    # reads batocera.conf only when it starts: until then it would hand a new
    # recomp to the console's usual emulator
    if any("%EMULATOR%" in (systems[name].findtext("command") or "") for name, _ in new):
        write_file(RESTART, "")
    for folder in {*adds, *removes}:
        edit_gamelist(folder, adds.get(folder, []), removes.get(folder, []))

    # Consoles with no recomp left go back to how they were
    used_systems = {e["system"] for e in entries}
    for path in cfg_files(ES_USER):
        m = re.fullmatch(re.escape(CFG_PREFIX) + r"(.+?)(\.\d+)?\.cfg", os.path.basename(path))
        if m and m.group(1) not in used_systems:
            changed |= drop_from_system(m.group(1))

    write_file(STATE, json.dumps({"entries": entries}, indent=1) + "\n")
    return changed


def es_get(what: str) -> str:
    try:
        return urllib.request.urlopen(ES_API + what, timeout=5).read().decode("utf-8", "replace")
    except OSError:
        return ""


def restart_waiting() -> bool:
    return os.path.exists(RESTART)


def reload_es(in_use: bool = False) -> None:
    """Have ES show what changed. When it has to restart for that, it does once
    no game runs; in_use: RecompLauncher or Recomp Settings is still open, so
    leave the restart for when it closes."""
    if in_use or not restart_waiting():
        es_get("/reloadgames")
    else:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--restart-es"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def restart_es() -> None:
    idle = 0
    while restart_waiting():
        time.sleep(1)
        idle = idle + 1 if "NO GAME RUNNING" in es_get("/runningGame") else 0
        if idle >= 3:
            os.remove(RESTART)
            # Batocera starts ES again when it closes. Not /restart: that
            # reboots the whole machine.
            es_get("/quit")


def locked_sync(remove_all: bool = False) -> bool:
    os.makedirs(APP_DIR, exist_ok=True)
    with open(APP_DIR + "/.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        return sync(remove_all)


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--watch":
        seen = None
        while True:
            now = []
            for p in (DATA_DIR + "/library.json", SETTINGS):
                try:
                    now.append(os.stat(p).st_mtime_ns)
                except OSError:
                    now.append(0)
            if now != seen:
                seen = now
                try:
                    if locked_sync():
                        reload_es(in_use=True)
                except Exception as e:  # noqa: BLE001 - keep watching
                    log(f"Sync failed: {type(e).__name__}: {e}")
            time.sleep(WATCH_DELAY)
    elif arg == "--remove":
        locked_sync(remove_all=True)  # the uninstaller restarts ES
    elif arg == "--restart-es":
        restart_es()
    elif arg in ("", "--boot"):
        if arg and restart_waiting():
            os.remove(RESTART)  # ES has just started
        if locked_sync() or restart_waiting():
            reload_es()
        elif not arg:
            log("Everything is up to date")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
