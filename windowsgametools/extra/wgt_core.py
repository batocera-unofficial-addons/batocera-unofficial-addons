"""Windows Game Tools: everything the app does, without the screens.

Each long job is a generator that yields events, so the screens can show its
progress while it runs on a thread:

    ("progress", fraction or None, text)   fraction 0..1, None = unknown
    ("log", line)
    ("done", message)                       the job finished
    ("error", message)                      the job stopped

Nothing here writes outside /userdata, and nothing touches the overlay.
WGT_ROOT puts every path under another folder, for testing off the box.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import tempfile
import tarfile
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field

ROOT = os.environ.get("WGT_ROOT", "")


def P(path: str) -> str:
    """A system path, under WGT_ROOT when testing."""
    return ROOT + path


VERSION = "1.0"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROMS = "/userdata/roms/windows"
BOTTLES = "/userdata/system/wine-bottles/windows"
WINE_EXE = "/userdata/system/wine/exe"  # Batocera runs these in the next game that starts
BACKUPS = "/userdata/saves/windows-game-tools/bottle-backups"
LOG = "/userdata/system/logs/windows-game-tools.log"
BATOCERA_CONF = "/userdata/system/batocera.conf"
WINETRICKS = "/usr/wine/winetricks"
RUNNER_DIRS = ("/usr/wine", "/userdata/system/wine/custom")

# What the old DRL Winconfig left behind (BUA's Winconfig uninstaller removes it)
OLD_WINCONFIG = ("/userdata/system/configs/bat-drl/WinConfig",
                 "/userdata/system/configs/bat-drl/redist",
                 "/userdata/roms/ports/- Windows Game Fix.sh")
OLD_WINCONFIG_UNINSTALL = ("https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/"
                           "raw/refs/heads/main/Winconfig_Windows_Game_Fix/Install_Winconfig_uninstall.sh")

GAME_FOLDER_SUFFIXES = (".pc", ".wine")
ARCHIVES = (".zip", ".7z", ".rar", ".wtgz", ".tgz", ".tar.gz")

# .exe files that are almost never the game itself
NOT_THE_GAME = re.compile(
    r"(?i)(unins|setup|install|redist|vcredist|vc_redist|dxsetup|directx|dotnet|ndp\d|"
    r"crash|report|oalinst|physx|ue4prereq|easyanticheat|eac_|battleye|"
    r"vc_?runtime|dxwebsetup|update|patch|touchup|cleanup|helper|cefprocess|"
    r"quicksfv|notification|unitycrash)")


def log(msg: str) -> None:
    try:
        os.makedirs(os.path.dirname(P(LOG)), exist_ok=True)
        with open(P(LOG), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def which(*names: str) -> str | None:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


# ------------------------------------------------------------------ games

@dataclass
class Game:
    path: str            # full path (under WGT_ROOT when testing)
    kind: str            # folder | wsquashfs | archive | exe
    name: str            # shown name: the file name without suffix
    file: str            # the file or folder name, as ES and the bottle know it
    launcher: str = ""   # what autorun.cmd runs ("" = none)
    bottles: list = field(default_factory=list)

    @property
    def needs_setup(self) -> bool:
        return self.kind == "folder" and not self.launcher and not self.file.endswith(".wine")

    @property
    def status(self) -> str:
        if self.kind == "archive":
            return "Archive: extract it to play"
        if self.kind == "wsquashfs":
            return "Compressed"
        if self.kind == "exe":
            return "Single .exe"
        if self.file.endswith(".wine"):
            return "Wine prefix"
        if not self.launcher:
            return "Needs a launcher"
        if not self.file.endswith(GAME_FOLDER_SUFFIXES):
            return "Folder needs .pc"
        return "Ready"


def strip_suffix(name: str) -> str:
    low = name.lower()
    for suf in GAME_FOLDER_SUFFIXES + (".wsquashfs",) + ARCHIVES:
        if low.endswith(suf):
            return name[: -len(suf)]
    return name


def read_autorun(folder: str) -> str:
    """The CMD line of a game's autorun.cmd, or ""."""
    try:
        with open(os.path.join(folder, "autorun.cmd"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.upper().startswith("CMD="):
                    return line[4:].strip().strip('"')
    except OSError:
        pass
    return ""


def find_bottles(file: str) -> list[str]:
    """Bottles Batocera made for a game: wine-bottles/windows/<runner>/<file>.wine,
    and the older layout without the runner folder."""
    base = P(BOTTLES)
    found = glob.glob(os.path.join(glob.escape(base), "*", glob.escape(file) + ".wine"))
    old = os.path.join(base, file + ".wine")
    if os.path.isdir(old) and os.path.exists(os.path.join(old, "system.reg")):
        found.append(old)
    return sorted(p for p in found if os.path.isdir(p))


def scan_games() -> list[Game]:
    roms = P(ROMS)
    games = []
    try:
        names = sorted(os.listdir(roms), key=str.lower)
    except OSError:
        return games
    for name in names:
        full = os.path.join(roms, name)
        low = name.lower()
        if name.startswith(".") or name in ("images", "videos", "manuals", "media"):
            continue
        if os.path.isdir(full):
            game = Game(full, "folder", strip_suffix(name), name, read_autorun(full))
        elif low.endswith(".wsquashfs"):
            game = Game(full, "wsquashfs", strip_suffix(name), name)
        elif low.endswith(ARCHIVES):
            game = Game(full, "archive", strip_suffix(name), name)
        elif low.endswith((".exe", ".lnk", ".bat")):
            game = Game(full, "exe", name.rsplit(".", 1)[0], name)
        else:
            continue
        game.bottles = find_bottles(name)
        games.append(game)
    return games


def list_exes(game: Game) -> list[tuple[str, int, bool]]:
    """The .exe files in a game folder as (relative path, size, likely the
    game), the likely ones first, biggest first."""
    out = []
    want = re.sub(r"[^a-z0-9]", "", game.name.lower())
    for root, dirs, files in os.walk(game.path):
        dirs[:] = [d for d in dirs if not d.lower().startswith(("_commonredist", "redist", "directx", "support"))]
        for name in files:
            if not name.lower().endswith(".exe"):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, game.path).replace(os.sep, "/")
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            likely = not NOT_THE_GAME.search(name)
            stem = re.sub(r"[^a-z0-9]", "", name.lower()[:-4])
            score = (likely, bool(want) and (stem in want or want in stem), -rel.count("/"), size)
            out.append((score, rel, size, likely))
    out.sort(reverse=True)
    return [(rel, size, likely) for _s, rel, size, likely in out]


def _rename_everywhere(old_file: str, new_file: str) -> None:
    """After a game folder is renamed, rename its bottles and its gamelist
    entry to match, so ES keeps its stats and the game keeps its settings."""
    for bottle in find_bottles(old_file):
        target = os.path.join(os.path.dirname(bottle), new_file + ".wine")
        if not os.path.exists(target):
            os.rename(bottle, target)
    gamelist = os.path.join(P(ROMS), "gamelist.xml")
    try:
        with open(gamelist, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return
    new_text = text.replace(f"<path>./{old_file}</path>", f"<path>./{new_file}</path>")
    if new_text != text:
        with open(gamelist + ".tmp", "w", encoding="utf-8") as f:
            f.write(new_text)
        os.replace(gamelist + ".tmp", gamelist)


def set_launcher(game: Game, rel_exe: str, args: str = "") -> tuple[bool, str]:
    """Write autorun.cmd for the chosen .exe and give the folder the .pc
    suffix Batocera needs. The old autorun.cmd is kept as autorun.cmd.bak."""
    if game.kind != "folder":
        return False, "Only a game folder can get a launcher."
    exe_dir, exe = os.path.split(rel_exe)
    cmd = f'"{exe}"' if " " in exe else exe
    if args.strip():
        cmd += " " + args.strip()
    autorun = os.path.join(game.path, "autorun.cmd")
    if os.path.exists(autorun):
        shutil.copy2(autorun, autorun + ".bak")
    with open(autorun, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f"DIR={exe_dir}\nCMD={cmd}\n")
    log(f"launcher: {game.path} -> {rel_exe}")
    msg = f"Launcher set to {exe}."
    if not game.file.lower().endswith(GAME_FOLDER_SUFFIXES):
        new_file = game.name + ".pc"
        new_path = os.path.join(os.path.dirname(game.path), new_file)
        if os.path.exists(new_path):
            return True, msg + f" Not renamed: {new_file} already exists."
        os.rename(game.path, new_path)
        _rename_everywhere(game.file, new_file)
        game.path, game.file = new_path, new_file
        msg += f" Folder renamed to {new_file}."
    game.launcher = rel_exe
    return True, msg


# ------------------------------------------------------------------ jobs

def _run(cmd: list[str], env: dict | None = None, cwd: str | None = None):
    """Run a command, yielding its output lines and any NN% it prints.
    Runs it on a pseudo-terminal where there is one, since mksquashfs and
    7z only print their progress to a terminal."""
    log("run: " + " ".join(cmd))
    try:
        import pty
    except ImportError:
        pty = None
    if pty is None:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=cwd)
        for raw in iter(proc.stdout.readline, b""):
            yield from _line_events(raw.decode("utf-8", "replace"))
        proc.wait()
        yield ("exit", proc.returncode)
        return
    master, slave = pty.openpty()
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=slave, stderr=slave, env=env, cwd=cwd)
    os.close(slave)
    buf = ""
    while True:
        try:
            chunk = os.read(master, 4096)
        except OSError:
            break
        if not chunk:
            break
        buf += chunk.decode("utf-8", "replace")
        parts = re.split(r"[\r\n]", buf)
        buf = parts.pop()
        for part in parts:
            yield from _line_events(part)
    os.close(master)
    proc.wait()
    yield ("exit", proc.returncode)


def _line_events(line: str):
    line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line).strip()
    if not line:
        return
    pct = re.findall(r"(\d{1,3})%", line)
    if pct:
        yield ("progress", min(100, int(pct[-1])) / 100, None)
        if not re.search(r"[A-Za-z]{3}", line):
            return
    yield ("log", line)


def _command_job(cmd, what: str, env=None, cwd=None):
    code = None
    for ev in _run(cmd, env, cwd):
        if ev[0] == "exit":
            code = ev[1]
        else:
            yield ev
    if code:
        yield ("error", f"{what} failed (exit code {code}).")
    return code == 0


def compress_game(game: Game, delete_original: bool):
    """Pack a game folder into <name>.wsquashfs, which Batocera mounts read-only
    when the game starts. Saves go to the bottle, so nothing is lost."""
    tool = which("mksquashfs")
    if not tool:
        yield ("error", "This Batocera has no mksquashfs.")
        return
    if not game.launcher and not game.file.endswith(".wine"):
        yield ("error", "Set a launcher first, so the compressed game knows what to run.")
        return
    dest = os.path.join(os.path.dirname(game.path), game.name + ".wsquashfs")
    if os.path.exists(dest):
        yield ("error", f"{os.path.basename(dest)} already exists.")
        return
    size = dir_size(game.path)
    free = shutil.disk_usage(os.path.dirname(game.path)).free
    if free < size * 0.9:
        yield ("error", f"Not enough free space: {human_size(size)} game, {human_size(free)} free.")
        return
    yield ("progress", 0.0, f"Compressing {human_size(size)}...")
    ok = yield from _command_job([tool, game.path, dest + ".part", "-comp", "zstd", "-b", "1M",
                                  "-noappend", "-no-xattrs"], "Compressing")
    if not ok:
        try:
            os.remove(dest + ".part")
        except OSError:
            pass
        return
    os.rename(dest + ".part", dest)
    new_size = os.path.getsize(dest)
    old_file = game.file
    _rename_everywhere(old_file, os.path.basename(dest))
    if delete_original:
        yield ("progress", None, "Removing the original folder...")
        shutil.rmtree(game.path, ignore_errors=True)
    log(f"compressed {game.path} -> {dest}")
    yield ("done", f"Compressed to {human_size(new_size)} (was {human_size(size)}).")


def extract_game(game: Game):
    """Unpack a .wsquashfs or an archive into a game folder next to it."""
    low = game.file.lower()
    dest = os.path.join(os.path.dirname(game.path), game.name + ".pc")
    if os.path.exists(dest):
        yield ("error", f"{os.path.basename(dest)} already exists.")
        return
    part = dest + ".part"
    shutil.rmtree(part, ignore_errors=True)
    yield ("progress", 0.0, "Extracting...")
    ok = True
    if low.endswith(".wsquashfs"):
        tool = which("unsquashfs")
        if not tool:
            yield ("error", "This Batocera has no unsquashfs.")
            return
        ok = yield from _command_job([tool, "-f", "-d", part, game.path], "Extracting")
    elif low.endswith(".zip"):
        with zipfile.ZipFile(game.path) as z:
            items = z.infolist()
            for i, item in enumerate(items):
                z.extract(item, part)
                if i % 25 == 0:
                    yield ("progress", i / max(1, len(items)), item.filename)
    elif low.endswith((".wtgz", ".tgz", ".tar.gz")):
        with tarfile.open(game.path) as t:
            items = t.getmembers()
            for i, item in enumerate(items):
                t.extract(item, part, filter="data") if hasattr(tarfile, "data_filter") else t.extract(item, part)
                if i % 25 == 0:
                    yield ("progress", i / max(1, len(items)), item.name)
    else:
        tool = which("7z", "7za", "7zr") if low.endswith(".7z") else which("7z", "unrar")
        if not tool:
            yield ("error", f"This Batocera has no tool for {os.path.splitext(low)[1]} files.")
            return
        if os.path.basename(tool) == "unrar":
            cmd = [tool, "x", "-o+", game.path, part + "/"]
        else:
            cmd = [tool, "x", "-y", "-bsp1", f"-o{part}", game.path]
        os.makedirs(part, exist_ok=True)
        ok = yield from _command_job(cmd, "Extracting")
    if not ok:
        shutil.rmtree(part, ignore_errors=True)
        return
    # An archive holding a single folder: use what is inside it
    inner = [e for e in os.listdir(part) if not e.startswith(".")]
    src = part
    if len(inner) == 1 and os.path.isdir(os.path.join(part, inner[0])):
        src = os.path.join(part, inner[0])
    if os.path.exists(os.path.join(src, "system.reg")):
        dest = dest[:-3] + ".wine"
    os.rename(src, dest)
    shutil.rmtree(part, ignore_errors=True)
    log(f"extracted {game.path} -> {dest}")
    yield ("done", f"Extracted to {os.path.basename(dest)}. The original file was kept.")


# ------------------------------------------------------------------ installers queued for every game


# Batocera runs every .exe in /userdata/system/wine/exe inside the next
# Windows game that starts, and moves it to wine/installed.exe only if it
# exits with 0. The old Wine Dependencies add-ons queued Visual C++ and
# DirectX installers there. On Batocera 44's default runner, wine-tkg, they
# fail (Microsoft's installers can't open their window, or exit with
# 2/43/183), so they stay queued and run again at every game start. This app
# installs per game instead (see VERBS), and offers to clear them.


def queued_installers() -> list[str]:
    """Programs waiting in wine/exe for the next game start."""
    try:
        names = os.listdir(P(WINE_EXE))
    except OSError:
        return []
    return sorted(n for n in names if n.lower().endswith(".exe"))


def remove_queued_installers() -> int:
    n = 0
    for name in queued_installers():
        try:
            os.remove(os.path.join(P(WINE_EXE), name))
            n += 1
        except OSError:
            pass
    try:
        os.rmdir(P(WINE_EXE))  # Batocera removes it too once it's empty
    except OSError:
        pass
    log(f"removed {n} queued installer(s) from wine/exe")
    return n


def download(url: str, dest: str):
    req = urllib.request.Request(url, headers={"User-Agent": "windows-game-tools/" + VERSION})
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        with open(dest + ".part", "wb") as f:
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                yield got, total
    os.replace(dest + ".part", dest)



# Visual C++ 2015-2022, installed by unpacking: Microsoft's installer can't
# open its window in Wine 11 (error 0x582, "Failed to load theme controls"),
# so winetricks' vcrun2022, which runs it after unpacking msvcp140.dll, fails
# there too. The DLLs sit in the installer's cabinets with an _x86 or _amd64
# suffix.
VC2022 = {"x86": "https://aka.ms/vs/17/release/vc_redist.x86.exe",
          "x64": "https://aka.ms/vs/17/release/vc_redist.x64.exe"}
VC2022_CACHE = "/userdata/system/.cache/winetricks/vcrun2022"  # shared with winetricks (see wine_env)
VC2022_OVERRIDES = ("concrt140", "msvcp140", "msvcp140_1", "msvcp140_2", "msvcp140_atomic_wait",
                    "msvcp140_codecvt_ids", "vcamp140", "vccorlib140", "vcomp140", "vcruntime140",
                    "vcruntime140_1", "vcruntime140_threads", "mfc140", "mfc140u")


def _vcrun2022_job(bottle: str):
    if not which("cabextract"):
        yield ("error", "cabextract is missing, so Visual C++ 2015-2022 can't be unpacked.")
        return False
    win = os.path.join(bottle, "drive_c", "windows")
    wow64 = os.path.isdir(os.path.join(win, "syswow64"))
    # 32-bit DLLs: syswow64 in a 64-bit bottle, system32 in a 32-bit one
    targets = {"x86": os.path.join(win, "syswow64" if wow64 else "system32")}
    if wow64:
        targets["x64"] = os.path.join(win, "system32")
    cache = P(VC2022_CACHE)
    os.makedirs(cache, exist_ok=True)
    for arch in targets:
        exe = os.path.join(cache, f"vc_redist.{arch}.exe")
        if not os.path.exists(exe):
            yield ("progress", 0.0, f"Downloading Visual C++ 2015-2022 ({arch})")
            try:
                for got, total in download(VC2022[arch], exe):
                    if total:
                        yield ("progress", got / total, f"Downloading Visual C++ 2015-2022 ({arch})")
            except OSError as e:
                yield ("error", f"Download failed: {e}")
                return False
    tmp = tempfile.mkdtemp(prefix="wgt-vc-", dir=os.path.join(win, "temp") if os.path.isdir(
        os.path.join(win, "temp")) else None)
    try:
        suffix = {"x86": "_x86", "x64": "_amd64"}
        copied = 0
        for arch, dest in targets.items():
            yield ("progress", 0.5, f"Unpacking Visual C++ 2015-2022 ({arch})")
            outer = os.path.join(tmp, arch)
            os.makedirs(outer)
            subprocess.run(["cabextract", "-q", "-d", outer, os.path.join(cache, f"vc_redist.{arch}.exe")],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            inner = os.path.join(tmp, arch + "-dll")
            os.makedirs(inner)
            for cab in sorted(os.listdir(outer)):
                if cab.startswith("a"):
                    subprocess.run(["cabextract", "-q", "-d", inner, "-F", "*.dll" + suffix[arch],
                                    os.path.join(outer, cab)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for name in os.listdir(inner):
                if name.lower().endswith(".dll" + suffix[arch]):
                    shutil.copyfile(os.path.join(inner, name),
                                    os.path.join(dest, name[: -len(suffix[arch])]))
                    copied += 1
        if not copied:
            yield ("error", "No Visual C++ DLLs found in the download. It may be damaged: try again.")
            for arch in targets:
                try:
                    os.remove(os.path.join(cache, f"vc_redist.{arch}.exe"))
                except OSError:
                    pass
            return False
        # Make Wine prefer these over its own builtin copies, as winetricks does
        reg = os.path.join(tmp, "overrides.reg")
        with open(reg, "w", encoding="utf-8", newline="\r\n") as f:
            f.write("REGEDIT4\n\n[HKEY_CURRENT_USER\\Software\\Wine\\DllOverrides]\n")
            for dll in VC2022_OVERRIDES:
                f.write(f'"{dll}"="native,builtin"\n')
        env = wine_env(bottle)
        # Bare "regedit.exe": wine-tkg can't start C:\windows\regedit.exe by path
        rc = subprocess.call([env["WINE"], "regedit.exe", "/S", "Z:" + reg.replace("/", "\\")],
                             env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if env.get("WINESERVER"):
            subprocess.call([env["WINESERVER"], "-w"], env=env)
        if rc != 0:
            yield ("error", f"Visual C++ 2015-2022: setting the DLL overrides failed ({rc}).")
            return False
        with open(os.path.join(bottle, "winetricks.log"), "a", encoding="utf-8") as f:
            f.write("vcrun2022\n")
        yield ("log", f"Visual C++ 2015-2022: {copied} DLLs unpacked into the bottle")
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@dataclass
class Verb:
    key: str
    title: str
    group: str


VERBS = [
    Verb("vcrun2022", "Visual C++ 2015-2022", "Visual C++"),
    Verb("vcrun2013", "Visual C++ 2013", "Visual C++"),
    Verb("vcrun2012", "Visual C++ 2012", "Visual C++"),
    Verb("vcrun2010", "Visual C++ 2010", "Visual C++"),
    Verb("vcrun2008", "Visual C++ 2008", "Visual C++"),
    Verb("vcrun2005", "Visual C++ 2005", "Visual C++"),
    Verb("d3dx9", "Direct3D 9 extensions (d3dx9)", "DirectX"),
    Verb("d3dx10", "Direct3D 10 extensions (d3dx10)", "DirectX"),
    Verb("d3dx11_43", "Direct3D 11 extensions (d3dx11)", "DirectX"),
    Verb("d3dcompiler_47", "Shader compiler 47", "DirectX"),
    Verb("xact", "XACT audio", "DirectX"),
    Verb("xinput", "XInput controllers", "DirectX"),
    Verb("dotnet48", ".NET Framework 4.8 (slow)", ".NET & XNA"),
    Verb("dotnet40", ".NET Framework 4.0", ".NET & XNA"),
    Verb("xna40", "XNA Framework 4.0", ".NET & XNA"),
    Verb("physx", "PhysX", "Other"),
    Verb("openal", "OpenAL audio", "Other"),
    Verb("corefonts", "Microsoft core fonts", "Other"),
    Verb("vb6run", "Visual Basic 6 runtime", "Other"),
    Verb("mfc42", "MFC 4.2", "Other"),
]


def _wine_in(runner_dir: str) -> str | None:
    """A runner's wine binary: bin/wine, as batocera-wine uses it, or
    files/bin/wine in a Proton build."""
    for rel in ("bin/wine", "files/bin/wine"):
        cand = os.path.join(runner_dir, rel)
        if os.path.exists(cand):
            return cand
    return None


def runners() -> list[str]:
    out = []
    for base in RUNNER_DIRS:
        for d in sorted(glob.glob(os.path.join(P(base), "*"))):
            if _wine_in(d):
                out.append(os.path.basename(d))
    return out


def runner_bin(bottle: str) -> str | None:
    """The wine binary for a bottle, found the way batocera-wine finds it: the
    runner it sits under (wine-bottles/windows/<runner>/), in /usr/wine for
    wine-tkg and wine-proton, else in wine/custom. None if that runner is gone:
    unlike batocera-wine this does not fall back to wine-tkg, because running
    another Wine version in a bottle can upgrade it in place."""
    name = os.path.basename(os.path.dirname(bottle))
    bases = RUNNER_DIRS if name in ("wine-tkg", "wine-proton") else RUNNER_DIRS[::-1]
    for base in bases:
        found = _wine_in(os.path.join(P(base), name))
        if found:
            return found
    return None


def wine_env(bottle: str) -> dict:
    env = dict(os.environ)
    wine = runner_bin(bottle)
    env["WINEPREFIX"] = bottle
    # winetricks keeps its downloads in $XDG_CACHE_HOME (else $HOME/.cache).
    # Started from ES, HOME can be / (seen on an RGS build), which on
    # Batocera is the small RAM overlay: keep them on /userdata instead.
    env["XDG_CACHE_HOME"] = P("/userdata/system/.cache")
    env["WINEDLLOVERRIDES"] = "winemenubuilder.exe=d"
    env.setdefault("DISPLAY", ":0.0")
    if wine:
        bindir = os.path.dirname(wine)
        env["WINE"] = wine
        env["WINESERVER"] = os.path.join(bindir, "wineserver")
        # Which wine64 winetricks uses for 64-bit prefixes, picked the way
        # batocera-wine picks it. Without this winetricks takes bin/wine64,
        # which in Batocera 44's wine-tkg can't start (no ntdll.so next to it).
        top = os.path.dirname(bindir)
        wine64 = wine  # new WoW64 builds: one wine for both
        for cand in (os.path.join(top, "lib", "wine", "x86_64-unix", "wine64"),
                     os.path.join(top, "lib64", "wine", "x86_64-unix", "wine64"),
                     os.path.join(bindir, "wine64")):
            if os.path.exists(cand) and cand != os.path.join(bindir, "wine64"):
                wine64 = cand
                break
        # ...and that wine64 goes through wgt_wine_shim.sh, which works around
        # wine-tkg failing on full C:\windows\... program paths
        shim = os.path.join(APP_DIR, "wgt_wine_shim.sh")
        if os.access(shim, os.X_OK):
            env["WGT_REAL_WINE"] = wine64
            env["WINE64"] = shim
        else:
            env["WINE64"] = wine64
    return env


def installed_verbs(bottle: str) -> set[str]:
    """What winetricks recorded as installed in this bottle."""
    try:
        with open(os.path.join(bottle, "winetricks.log"), encoding="utf-8", errors="replace") as f:
            return {line.strip() for line in f if line.strip()}
    except OSError:
        return set()


def winetricks_job(bottle: str, verbs: list[str]):
    if not os.path.exists(P(WINETRICKS)):
        yield ("error", "Winetricks is not part of this Batocera.")
        return
    if not runner_bin(bottle):
        yield ("error", f"This bottle's Wine version ({os.path.basename(os.path.dirname(bottle))}) "
                        "isn't installed anymore.")
        return
    if not which("cabextract"):
        yield ("log", "Note: cabextract is missing, so some components may fail.")
    total = len(verbs)
    for n, verb in enumerate(verbs):
        yield ("progress", n / total, f"Installing {verb} ({n + 1} of {total})")
        if verb == "vcrun2022":
            ok = yield from _vcrun2022_job(bottle)
        else:
            ok = True
            for ev in _command_job(["/bin/bash", P(WINETRICKS), "--unattended", verb], f"{verb}",
                                   env=wine_env(bottle)):
                if ev[0] == "error":
                    ok = False
                    if verb.startswith("vcrun"):
                        # Seen on Batocera 44: Microsoft's 2005-2022 installers fail in
                        # Wine 11 (exit 2, 43, 130 or 183), on wine-tkg and wine-proton
                        ev = ("error", f"{ev[1]} Microsoft's installer doesn't run in this Wine. "
                                       "If the game needs it, back up the bottle and try another "
                                       "Wine runner for the game.")
                yield ev
        if not ok:
            return
    log(f"winetricks {bottle}: {' '.join(verbs)}")
    yield ("done", f"Installed {total} component(s).")


WINE_TOOLS = {
    "winecfg": ["winecfg"],
    "regedit": ["regedit"],
    "explorer": ["explorer"],
    "taskmgr": ["taskmgr"],
}


def run_wine_tool(bottle: str, tool: str) -> int:
    """Run a Wine program in a bottle and wait for it to close."""
    wine = runner_bin(bottle)
    if not wine:
        return 1
    return subprocess.call([wine] + WINE_TOOLS[tool], env=wine_env(bottle))


def kill_wine(bottle: str) -> None:
    env = wine_env(bottle)
    server = env.get("WINESERVER")
    if server and os.path.exists(server):
        subprocess.call([server, "-k"], env=env)


def backup_bottle(bottle: str):
    os.makedirs(P(BACKUPS), exist_ok=True)
    runner = os.path.basename(os.path.dirname(bottle))
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(P(BACKUPS), f"{os.path.basename(bottle)}@{runner}@{stamp}.tar.gz")
    # Every entry, folders included: empty folders matter, and links to
    # folders (dosdevices/c: -> ../drive_c, z: -> /) are listed by os.walk as
    # folders it doesn't enter. tarfile stores links as links.
    files = [bottle]
    for root, dirs, names in os.walk(bottle):
        files += [os.path.join(root, n) for n in dirs + names]
    yield ("progress", 0.0, "Backing up the bottle...")
    with tarfile.open(dest + ".part", "w:gz", compresslevel=3) as t:
        for i, path in enumerate(files):
            t.add(path, os.path.relpath(path, os.path.dirname(bottle)), recursive=False)
            if i % 50 == 0:
                yield ("progress", i / max(1, len(files)), os.path.relpath(path, bottle))
    os.replace(dest + ".part", dest)
    log(f"backup {bottle} -> {dest}")
    yield ("done", f"Saved {human_size(os.path.getsize(dest))} backup.")


@dataclass
class Backup:
    path: str
    bottle: str     # <file>.wine
    runner: str
    when: str
    size: int


def list_backups(file: str | None = None) -> list[Backup]:
    out = []
    for path in glob.glob(os.path.join(P(BACKUPS), "*.tar.gz")):
        parts = os.path.basename(path)[: -len(".tar.gz")].split("@")
        if len(parts) != 3:
            continue
        bottle, runner, stamp = parts
        if file and bottle != file + ".wine":
            continue
        when = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}"
        out.append(Backup(path, bottle, runner, when, os.path.getsize(path)))
    return sorted(out, key=lambda b: b.path, reverse=True)


def _bottle_filter(member: tarfile.TarInfo, dest: str):
    """tarfile's safe "data" filter, but links may point anywhere: bottles
    are full of them on purpose (dosdevices z: -> /, com1 -> /dev/ttyS0, and
    the DXVK DLLs Batocera links in from /usr/wine/dxvk). The "tar" filter
    still refuses link names outside the bottle, and anything later written
    through a link that leaves it is refused by the data filter."""
    if member.issym():
        return tarfile.tar_filter(member, dest)
    return tarfile.data_filter(member, dest)


def restore_backup(b: Backup):
    """Replace the bottle with the backup. The current bottle is moved aside
    first and only deleted once the backup is back in place."""
    parent = os.path.join(P(BOTTLES), b.runner)
    target = os.path.join(parent, b.bottle)
    aside = target + ".before-restore"
    os.makedirs(parent, exist_ok=True)
    shutil.rmtree(aside, ignore_errors=True)
    if os.path.exists(target):
        os.rename(target, aside)
    yield ("progress", None, "Restoring...")
    try:
        with tarfile.open(b.path) as t:
            members = [m for m in t.getmembers()
                       if m.name.split("/")[0] == b.bottle and ".." not in m.name.split("/")]
            for i, m in enumerate(members):
                t.extract(m, parent, filter=_bottle_filter)
                if i % 50 == 0:
                    yield ("progress", i / max(1, len(members)), m.name)
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(target, ignore_errors=True)
        if os.path.exists(aside):
            os.rename(aside, target)
        yield ("error", f"Restore failed, nothing changed: {e}")
        return
    shutil.rmtree(aside, ignore_errors=True)
    log(f"restored {b.path}")
    yield ("done", "Bottle restored.")


def delete_bottle(bottle: str) -> None:
    log(f"deleted bottle {bottle}")
    shutil.rmtree(bottle)


# ------------------------------------------------------------------ old Winconfig

def old_winconfig_found() -> bool:
    return any(os.path.exists(P(p)) for p in OLD_WINCONFIG)


def remove_old_winconfig():
    """Run BUA's Winconfig uninstaller, which also undoes what Winconfig did
    to games and bottles."""
    yield ("progress", None, "Removing the old Winconfig...")
    cmd = ["/bin/bash", "-c", f"curl -fsSL '{OLD_WINCONFIG_UNINSTALL}' | bash"]
    ok = yield from _command_job(cmd, "Removing Winconfig")
    if ok:
        yield ("done", "The old Winconfig was removed.")
