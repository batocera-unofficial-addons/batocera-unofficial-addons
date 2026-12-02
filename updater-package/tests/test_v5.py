"""Headless checks for updater package v5: the update catalog from the
BUA repo (BUA_REPO_CATALOG_V1), incomplete installs
(BUA_INCOMPLETE_INSTALL_V1) and referenced scripts
(BUA_REFERENCED_SCRIPTS_V1). Expects /userdata/system/add-ons/bua/updater
with a catalog built for BUA's current app list (run_tests.sh sets it up)."""
import json, os, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
import pygame  # noqa: F401  (stand-in)

ADDONS = "/userdata/system/add-ons"
g = {"__name__": "bua_test", "__file__": "bua_installerx86.py"}
exec(compile(open(os.path.join(HERE, "bua_installerx86.py")).read(), "bua_installerx86.py", "exec"), g)
g["run_hooks"] = lambda *a, **k: None
assert g["load_updater_package"](ADDONS + "/bua/updater/bua_updater_overlay.py")
if os.environ.get("BUA_APPS_JSON"):  # the checkout's app list, not main's
    g["APPS_JSON_URL"] = "file://" + os.path.abspath(os.environ["BUA_APPS_JSON"])
g["load_app_tables"]()
APPS = g["APPS"]
failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        failures.append(name)


work = tempfile.mkdtemp(prefix="bua-v5-test-")
manifest_path = g["GLOBAL_MANIFEST_PATH"]
built = json.loads(manifest_path.read_text(encoding="utf-8"))
print("apps in BUA list:", len(APPS), "| catalog entries:", len(built["apps"]))

# A "repo catalog" like the BUA repo's CI makes: same builder, repo mode.
repo_catalog = dict(built, frontend="repo")
for entry in repo_catalog["apps"]:
    entry["cached_installer"] = None
good = os.path.join(work, "update-catalog.json")
open(good, "w").write(json.dumps(repo_catalog, indent=2, sort_keys=True))
g["REPO_CATALOG_CACHE"] = g["Path"](work) / "cache" / "update-catalog.json"

# 1. Download: a valid catalog is cached; a broken one keeps the last good copy.
g["REPO_CATALOG_URL"] = "file://" + good
check("valid catalog downloaded into the cache", g["download_repo_catalog"](timeout=5)
      and g["REPO_CATALOG_CACHE"].read_bytes() == open(good, "rb").read())
bad = os.path.join(work, "bad.json")
open(bad, "w").write('{"schema": 1, "apps": "nope"}')
g["REPO_CATALOG_URL"] = "file://" + bad
check("invalid catalog rejected, last good copy kept", g["download_repo_catalog"](timeout=5)
      and g["REPO_CATALOG_CACHE"].read_bytes() == open(good, "rb").read())
g["REPO_CATALOG_URL"] = "file://" + os.path.join(work, "missing.json")
check("unreachable catalog keeps last good copy", g["download_repo_catalog"](timeout=5))
mtime = g["REPO_CATALOG_CACHE"].stat().st_mtime
g["REPO_CATALOG_URL"] = "file://" + good
g["download_repo_catalog"](timeout=5, force=False)
check("startup download skipped when the cache is fresh", g["REPO_CATALOG_CACHE"].stat().st_mtime == mtime)

# 2. Install: a catalog covering every live app becomes the active one and
#    counts as current, so the slow rebuild on the box is skipped.
manifest_path.write_text('{"schema": 1, "apps": [{"app": "stale"}]}', encoding="utf-8")
g["GLOBAL_MANIFEST_FINGERPRINT_PATH"].write_text("old\n", encoding="utf-8")
g["DEV_REGISTRATION_ADAPTERS"].clear()
check("covering catalog installed", g["install_repo_catalog"]())
check("installed catalog is the repo catalog", manifest_path.read_bytes() == open(good, "rb").read())
builder = g["GLOBAL_MANIFEST_BUILDER"]
g["GLOBAL_MANIFEST_BUILDER"] = g["Path"]("/nonexistent/builder.py")  # a rebuild would fail
result = g["ensure_global_manifest_current"]()
g["GLOBAL_MANIFEST_BUILDER"] = builder
check("no rebuild needed after install", result.get("current") and not result.get("rebuilt"), str(result))
check("registration adapters mapped again", "Sunshine" in g["DEV_REGISTRATION_ADAPTERS"])
check("second install is a no-op", g["install_repo_catalog"]())

short = dict(repo_catalog, apps=[e for e in repo_catalog["apps"] if e["app"] != "Sunshine"])
g["REPO_CATALOG_CACHE"].write_text(json.dumps(short), encoding="utf-8")
before = manifest_path.read_bytes()
check("catalog missing a live app is not used", not g["install_repo_catalog"]()
      and manifest_path.read_bytes() == before)
g["REPO_CATALOG_CACHE"].write_bytes(open(good, "rb").read())
g["install_repo_catalog"]()

# 3. Incomplete installs.
sun_entry = g["get_global_manifest_entry"]("Sunshine") or {}
check("catalog knows Sunshine's add-on folder", sun_entry.get("addon_dirs") == ["sunshine"],
      str(sun_entry.get("addon_dirs")))
history_file = g["HISTORY_FILE"]
sun_dir = os.path.join(ADDONS, "sunshine")
saved_history = open(history_file).read() if os.path.exists(history_file) else None
had_sun_dir = os.path.exists(sun_dir)
saved_state = g["get_package_state"]("Sunshine")
g["remove_package_state"]("Sunshine")  # only the history decides below
check("test box has no real Sunshine folder", not had_sun_dir)
try:
    os.makedirs(sun_dir, exist_ok=True)
    json.dump({"Sunshine": [{"date": "2026-11-30 10:00:00", "success": True}]}, open(history_file, "w"))
    g["_get_release_version_status"] = lambda app: {
        "status": "current", "needs_update": False, "installed_version": "v1",
        "latest_version": "v1", "latest_source": "test", "latest_update_identity": "v1"}
    g["get_installer_change"] = lambda app: None

    inc = g["get_incomplete_install"]("Sunshine")
    check("recorded install with an empty folder is incomplete", inc == {"folders": [sun_dir]}, str(inc))
    status = g["get_app_version_status"]("Sunshine")
    check("status offers it as an update", status.get("status") == "update_available"
          and status.get("needs_update") is True and status.get("install_incomplete"), str(status)[:200])
    check("release fingerprint set (queue accepts it)", g["_bua_release_fingerprint"](status) is not None)
    cmd, err = g["build_parent_update_command"]("Sunshine", status)
    check("update reinstalls with Sunshine's own installer",
          cmd == APPS["Sunshine"] and g["UPDATE_METHODS"].get("Sunshine") == "reinstall", f"{cmd} {err}")

    scan = g["_UpdaterScanState"](["Sunshine"])
    g["UpdaterScreen"]._scan_selected(scan, ["Sunshine"], use_cache=False)
    item = next((i for i in scan.items if i[0] == "Sunshine"), None)
    check("Updater screen shows 'Install incomplete', not pre-ticked",
          item is not None and item[1] == "Install incomplete" and item[2] is True
          and not scan.selected.get("Sunshine"), str(item) + " " + str(scan.selected))
    check("detail names the empty folder", item is not None and sun_dir in item[3], str(item))

    open(os.path.join(sun_dir, "sunshine.AppImage"), "w").write("x")
    check("folder with files is complete", g["get_incomplete_install"]("Sunshine") is None)
    os.remove(os.path.join(sun_dir, "sunshine.AppImage"))
    os.makedirs(os.path.join(sun_dir, "lib"))
    check("only empty subfolders still counts as incomplete", g["get_incomplete_install"]("Sunshine") is not None)
    json.dump({"Sunshine": [{"date": "2026-11-30 10:00:00", "success": False}]}, open(history_file, "w"))
    check("failed install is not flagged", g["get_incomplete_install"]("Sunshine") is None)
    g["set_package_state"]("Sunshine", {"app_version": "v1"})
    check("install recorded by the updater alone is flagged", g["get_incomplete_install"]("Sunshine") is not None)
    g["remove_package_state"]("Sunshine")
    check("app with no add-on folders is never flagged",
          g["get_incomplete_install"]("Switch") is None)
finally:
    if saved_state:
        g["set_package_state"]("Sunshine", saved_state)
    if not had_sun_dir:
        shutil.rmtree(sun_dir, ignore_errors=True)
    if saved_history is None:
        os.remove(history_file)
    else:
        open(history_file, "w").write(saved_history)

# 4. Referenced scripts from the catalog feed the installer-change check.
exec(compile(open(ADDONS + "/bua/updater/bua_updater_overlay.py").read(), "overlay", "exec"), g)  # undo the stubs above
g["run_hooks"] = lambda *a, **k: None
entries = json.loads(manifest_path.read_text(encoding="utf-8"))["apps"]
app = next(e["app"] for e in entries if e.get("referenced_scripts") and e["app"] in APPS)
ref = next(e["referenced_scripts"][0] for e in entries if e["app"] == app)
g["_bua_install_time"] = lambda a: time.time() - 86400
g["_bua_script_date"] = lambda path: time.time() if path == ref else None
change = g["get_installer_change"](app)
check(f"script {ref} used by {app} counts as an installer change", (change or {}).get("script") == ref, str(change))

# 5. Translations.
import re
overlay = open(ADDONS + "/bua/updater/bua_updater_overlay.py").read()
keys = set(re.findall(r'\btr\(\s*"([a-z0-9_]+)"', overlay))
tdir = ADDONS + "/bua/updater/translation"
missing = [f"{f}:{k}" for f in os.listdir(tdir) for k in keys if k not in json.load(open(os.path.join(tdir, f)))]
check("every tr() key exists in all languages", not missing, ", ".join(missing[:5]))

shutil.rmtree(work, ignore_errors=True)
print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
