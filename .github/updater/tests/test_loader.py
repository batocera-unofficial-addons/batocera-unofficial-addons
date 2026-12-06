"""BUA's Updater loader (load_updater_package in app/bua_installerx86.py):
the Updater is downloaded from main into a temporary folder each start and
nothing is kept on the box. Downloads point at this checkout (file://)."""
import glob, json, os, shutil, tempfile

from bua_test_env import g, UPDATER, check, finish

BUA_DIR = "/userdata/system/add-ons/bua"
tmp_root = tempfile.gettempdir()
updater_dirs = lambda: set(glob.glob(os.path.join(tmp_root, "bua-updater-*")))
builtin_screen = g["UpdaterScreen"]

# files.json lists the overlay and only files that exist
listing = json.load(open(os.path.join(UPDATER, "files.json")))
check("files.json lists the overlay", "bua_updater_overlay.py" in listing["files"])
missing = [f for f in listing["files"] if not os.path.isfile(os.path.join(UPDATER, f))]
check("files.json lists only files in app/updater/", not missing, str(missing))

# Offline (or main unreachable): nothing changes, nothing is left behind
real_base = g["UPDATER_BASE_URL"]
g["UPDATER_BASE_URL"] = "file://" + os.path.join(tmp_root, "no-such-updater")
before = updater_dirs()
check("offline: not loaded", g["load_updater_package"]() is False)
check("offline: the reason is kept for the Updater menu", bool(g["UPDATER_LOAD_ERROR"]), g["UPDATER_LOAD_ERROR"])
check("offline: BUA's own Updater screen is untouched", g["UpdaterScreen"] is builtin_screen)
check("offline: no temporary folder left", updater_dirs() == before and not g["UPDATER_DIR"])
message = g["t"]("updater_cannot_check").replace("{error}", g["UPDATER_LOAD_ERROR"][:160])
check("offline: the menu's message says it can't check",
      message.startswith("Can't check for updates right now"), message)

# Unsafe paths in files.json are refused
fake = tempfile.mkdtemp(prefix="bua-fake-updater-")
shutil.copy(os.path.join(UPDATER, "bua_updater_overlay.py"), fake)
json.dump({"schema": 1, "files": ["bua_updater_overlay.py", "../outside.txt"]},
          open(os.path.join(fake, "files.json"), "w"))
g["UPDATER_BASE_URL"] = "file://" + fake
check("files.json with ../ is refused", g["load_updater_package"]() is False
      and "unsafe" in g["UPDATER_LOAD_ERROR"], g["UPDATER_LOAD_ERROR"])
shutil.rmtree(fake)

# The old installed package's leftovers go once the Updater loads from main
os.makedirs(BUA_DIR + "/updater/catalog", exist_ok=True)
open(BUA_DIR + "/updater/bua_updater_overlay.py", "w").write("# old package\n")
os.makedirs(BUA_DIR + "/.updater-cache/github-api", exist_ok=True)
open(BUA_DIR + "/.updater-cache/update-catalog.json", "w").write("{}")
switch_cache = BUA_DIR + "/.updater-cache/switch-component-assets.json"
had_switch_cache = os.path.exists(switch_cache)
if not had_switch_cache:
    open(switch_cache, "w").write("{}")

# Loading from the checkout
g["UPDATER_BASE_URL"] = real_base
check("loads from main (this checkout)", g["load_updater_package"](), g["UPDATER_LOAD_ERROR"])
run_dir = g["UPDATER_DIR"]
check("runs from a temporary folder", run_dir.startswith(tmp_root) and os.path.isdir(run_dir), run_dir)
got = sorted(os.path.relpath(os.path.join(r, f), run_dir) for r, _d, fs in os.walk(run_dir) for f in fs)
check("the folder holds exactly files.json's files", got == sorted(listing["files"]), str(got)[:200])
check("the Updater screen is the one from main", g["UpdaterScreen"] is not builtin_screen)
check("old package folder removed", not os.path.exists(BUA_DIR + "/updater"))
check("old GitHub answer cache and saved catalog removed",
      not os.path.exists(BUA_DIR + "/.updater-cache/github-api")
      and not os.path.exists(BUA_DIR + "/.updater-cache/update-catalog.json"))
check("the Switch hash cache is kept", os.path.exists(switch_cache))
if not had_switch_cache:
    os.remove(switch_cache)
check("loading again is a no-op", g["load_updater_package"]() and g["UPDATER_DIR"] == run_dir)

# On-demand files land in the same folder; unsafe names are refused
path = g["updater_fetch_file"]("integrations/apply_switch_nextendo.py")
check("on-demand file downloaded into this run's folder", path.startswith(run_dir) and os.path.isfile(path))
try:
    g["updater_fetch_file"]("../../etc/passwd")
    check("unsafe on-demand path refused", False)
except ValueError:
    check("unsafe on-demand path refused", True)

# At exit the folder goes
g["_remove_updater_dir"]()
check("temporary folder removed at exit", not os.path.exists(run_dir))
check("nothing of the Updater is kept in BUA's folder", not os.path.exists(BUA_DIR + "/updater"))

finish()
