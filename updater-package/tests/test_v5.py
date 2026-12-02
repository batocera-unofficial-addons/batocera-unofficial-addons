"""Headless checks for updater package v5: update data from BUA's main
only, in memory (BUA_CATALOG_FROM_MAIN_V2), latest versions from
latest-versions.json (BUA_LATEST_VERSIONS_V1), the Switch hash check,
incomplete installs (BUA_INCOMPLETE_INSTALL_V1) and referenced scripts
(BUA_REFERENCED_SCRIPTS_V1). run_tests.sh sets up the package, builds
the catalog (BUA_TEST_CATALOG) and picks latest-versions.json
(BUA_TEST_LATEST)."""
import json, os, shutil, subprocess, sys, tempfile, time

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
CATALOG = os.environ["BUA_TEST_CATALOG"]
LATEST = os.environ["BUA_TEST_LATEST"]
built = json.load(open(CATALOG))
latest = json.load(open(LATEST))
print("apps in BUA list:", len(APPS), "| catalog entries:", len(built["apps"]),
      "| latest-versions repos:", len(latest["repos"]))


def use(catalog_path, latest_path):
    g["REPO_CATALOG_URL"] = "file://" + catalog_path
    g["LATEST_VERSIONS_URL"] = "file://" + latest_path
    return g["refresh_update_data"](timeout=5)


cache_dir = os.path.join(ADDONS, "bua", ".updater-cache")
before_files = set(os.listdir(cache_dir)) if os.path.isdir(cache_dir) else set()

# 1. Update data comes from main, fresh, into memory only (BUA_CATALOG_FROM_MAIN_V2).
check("catalog and latest versions downloaded", use(CATALOG, LATEST) is None)
check("catalog in memory", g["get_global_manifest_entry"]("Sunshine") is not None)
check("registration adapters mapped from it", "Sunshine" in g["DEV_REGISTRATION_ADAPTERS"])
after_files = set(os.listdir(cache_dir)) if os.path.isdir(cache_dir) else set()
check("nothing saved on the box", after_files == before_files, str(after_files - before_files))
check("no catalog shipped in the package",
      not os.path.exists(ADDONS + "/bua/updater/catalog/global/global-update-manifest.json"))
bad = os.path.join(work, "bad.json")
open(bad, "w").write('{"schema": 1, "apps": "nope"}')
err = use(bad, LATEST)
check("broken catalog: refused with a reason", bool(err) and "not an update catalog" in err, str(err))
check("broken catalog: nothing older used either", g["get_global_manifest_entry"]("Sunshine") is None
      and not g["DEV_REGISTRATION_ADAPTERS"].get("Sunshine"))
err = use(CATALOG, os.path.join(work, "missing.json"))
check("missing latest-versions.json: refused", bool(err))
check("update data restored", use(CATALOG, LATEST) is None)

# 2. A scan that can't download says so and lists nothing.
g["REPO_CATALOG_URL"] = "file://" + os.path.join(work, "missing.json")
scan = g["_UpdaterScanState"](["Sunshine"])
g["UpdaterScreen"]._scan_selected(scan, ["Sunshine"], use_cache=False)
check("offline scan: \"Can't check for updates right now\"",
      "Can't check for updates right now" in str(scan.error) and not scan.items, str(scan.error))
check("update data restored again", use(CATALOG, LATEST) is None)

# 3. Latest versions from latest-versions.json, not the GitHub API (BUA_LATEST_VERSIONS_V1).
sun_tag = latest["repos"]["SunshineStream/Sunshine"]["tag"]
check("Sunshine's latest release from latest-versions.json",
      g["get_latest_github_release_version"]("SunshineStream", "Sunshine") == sun_tag)
check("repo names match regardless of case",
      g["get_latest_github_release_version"]("sunshinestream", "sunshine") == sun_tag)
check("repo not listed: no answer (and no API call)",
      g["get_latest_github_release_version"]("nobody", "nothing") is None)
adapter_dir = ADDONS + "/bua/updater/converted"
api_calls = [os.path.join(r, f) for r, _d, fs in os.walk(adapter_dir) for f in fs
             if "api.github.com" in open(os.path.join(r, f), errors="ignore").read()]
check("no registration adapter calls the GitHub API", not api_calls, ", ".join(api_calls[:3]))

app_api = next((a for a, keys in latest["apps"].items() if a in APPS and len(keys) == 1 and "@" not in keys[0]
                and "BUA_LATEST_VERSIONS_V1" in open(g["get_dev_registration_adapter"](a) or os.devnull).read()), None)
check("an add-on whose adapter used the API is in latest-versions.json", app_api is not None)
if app_api:
    owner, repo = latest["apps"][app_api][0].split("/")
    entry = latest["repos"][latest["apps"][app_api][0]]
    real_names = g["release_asset_names"]
    g["release_asset_names"] = lambda o, r, t: [f"{repo}-x86_64.AppImage"]
    snap = g["get_catalog_registration_snapshot"](app_api, use_cache=False)
    g["release_asset_names"] = real_names
    reg = snap.get("registration") or {}
    check(f"{app_api}: version from latest-versions.json ({entry['tag']})",
          snap.get("supported") and reg.get("app_version") == entry["tag"], str(snap)[:300])
    check(f"{app_api}: identity marked as latest-release",
          str(reg.get("update_identity", "")).startswith("latest-release:"), str(reg)[:200])

# Different kinds of identity at the same version are not an update.
real = {k: g[k] for k in ("get_registered_version_metadata", "get_catalog_registration_snapshot",
                          "get_latest_app_version")}
g["get_registered_version_metadata"] = lambda a: {"app_version": "v1.2", "update_identity": "github-release:7:aaa"}
g["get_latest_app_version"] = lambda a: None
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True, "registration": {
    "app_version": "v1.2", "update_identity": "latest-release:7:bbb"}}
st = g["_get_release_version_status"]("Celeste 64")
check("API identity vs latest-versions identity, same version: up to date", st.get("status") == "current", str(st)[:200])
g["get_registered_version_metadata"] = lambda a: {"app_version": "v1.2", "update_identity": "latest-release:7:aaa"}
st = g["_get_release_version_status"]("Celeste 64")
check("same kind, re-uploaded release: update", st.get("status") == "update_available", str(st)[:200])
g.update(real)

# No GitHub API calls and no saved installer copies in the code that runs
# on a box (review of #269): overlay, adapters, integrations, tools.
on_box = [ADDONS + "/bua/updater/bua_updater_overlay.py",
          ADDONS + "/bua/updater/catalog/switch_component_binding.py",
          ADDONS + "/bua/updater/catalog/reinstall_safety.py"]
for sub in ("converted", "integrations", "tools"):
    for r, _d, fs in os.walk(ADDONS + "/bua/updater/" + sub):
        on_box += [os.path.join(r, f) for f in fs if f.endswith((".py", ".sh"))]
api = [p for p in on_box if "api.github.com" in open(p, errors="ignore").read()]
check("no GitHub API call in code that runs on the box", not api, ", ".join(api[:3]))
cached = [p for p in on_box if "cached_installer" in open(p, errors="ignore").read()]
check("nothing reads a cached installer copy", not cached, ", ".join(cached))
check("catalog entries carry no cached_installer field",
      not any("cached_installer" in e for e in built["apps"]))
real_entry = g["get_global_manifest_entry"]
g["get_global_manifest_entry"] = lambda a: {"reinstall_safety": {"verdict": "may_reset", "paths": ["x"]}}
check("reinstall safety comes from the catalog", g["get_reinstall_safety"]("Sunshine")["verdict"] == "may_reset")
g["get_global_manifest_entry"] = lambda a: {}
check("no verdict in the catalog: unknown (the Updater asks first)",
      g["get_reinstall_safety"]("Sunshine")["verdict"] == "unknown")
g["get_global_manifest_entry"] = real_entry

# 4. Switch: a saved hash is used only while the server still says the same.
sys.path.insert(0, ADDONS + "/bua/updater/catalog")
import switch_component_binding as scb
downloads = []
def fake_download(url, path):
    downloads.append(url); open(path, "wb").write(b"payload")
cache = {}
scb.describe_remote_asset("https://x/a", False, cache, download=fake_download, fingerprint=lambda u: "10|Mon")
scb.describe_remote_asset("https://x/a", False, cache, download=fake_download, fingerprint=lambda u: "10|Mon")
check("Switch: same size and upload time, hash reused", len(downloads) == 1)
scb.describe_remote_asset("https://x/a", False, cache, download=fake_download, fingerprint=lambda u: "12|Tue")
check("Switch: re-uploaded file, downloaded and hashed again", len(downloads) == 2)
scb.describe_remote_asset("https://x/b", False, cache, download=fake_download, fingerprint=lambda u: None)
scb.describe_remote_asset("https://x/b", False, cache, download=fake_download, fingerprint=lambda u: None)
check("Switch: server doesn't say, nothing reused or saved", len(downloads) == 4 and "https://x/b" not in cache)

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

    # Right after an install that exited 0 but left the folder empty.
    shown = []
    real_push = g["push_screen"]
    g["push_screen"] = lambda screen: shown.append(screen)
    g["_REGISTRATION_FILES"].pop("Sunshine", None)
    g["remove_package_state"]("Sunshine")
    g["_hook_job_finished"]("Sunshine", True)
    g["push_screen"] = real_push
    check("empty install warned about straight away", len(shown) == 1
          and isinstance(shown[0], g["InfoDialog"]), str(shown))
    check("empty install gets no version recorded", not g["get_package_state"]("Sunshine"))

    # A scan whose catalog can't be refreshed says so on screen.
    real = (g["install_repo_catalog"], g["ensure_global_manifest_current"])
    g["install_repo_catalog"] = lambda: False
    g["ensure_global_manifest_current"] = lambda progress=None: {"rebuilt": False, "current": False,
                                                                 "error": "Manifest rebuild exited 1"}
    scan = g["_UpdaterScanState"](["Sunshine"])
    g["UpdaterScreen"]._scan_selected(scan, ["Sunshine"], use_cache=False)
    g["install_repo_catalog"], g["ensure_global_manifest_current"] = real
    check("stale catalog shown as a notice on the results screen",
          "could not be refreshed" in str(scan.notice) and "exited 1" in str(scan.notice), str(scan.notice))
    scan = g["_UpdaterScanState"](["Sunshine"])
    g["UpdaterScreen"]._scan_selected(scan, ["Sunshine"], use_cache=False)
    check("no notice when the catalog is fine", scan.notice is None, str(scan.notice))

    open(os.path.join(sun_dir, "sunshine.AppImage"), "w").write("x")
    check("folder with files is complete", g["get_incomplete_install"]("Sunshine") is None)
    shown = []
    g["push_screen"] = lambda screen: shown.append(screen)
    g["_hook_job_finished"]("Sunshine", True)
    g["push_screen"] = real_push
    check("no warning when the install put files there", not shown)
    g["remove_package_state"]("Sunshine")  # that install may have recorded a version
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
use(CATALOG, LATEST)
entries = built["apps"]
app = next(e["app"] for e in entries if e.get("referenced_scripts") and e["app"] in APPS)
ref = next(e["referenced_scripts"][0] for e in entries if e["app"] == app)
g["_bua_install_time"] = lambda a: time.time() - 86400
g["_bua_script_date"] = lambda path: time.time() if path == ref else None
change = g["get_installer_change"](app)
check(f"script {ref} used by {app} counts as an installer change", (change or {}).get("script") == ref, str(change))

# 5. A moved GitHub repo is followed when GitHub confirms the move.
real_text = open(g["get_dev_registration_adapter"]("Sunshine")).read()
check("Sunshine's adapter still names LizardByte", "local bua_owner='LizardByte'" in real_text)
g["_github_repo_moved"] = lambda *a: True
moved = g["_bua_follow_moved_repo"]("Sunshine", real_text)
check("confirmed move: adapter follows SunshineStream/Sunshine",
      "local bua_owner='SunshineStream'" in moved and "local bua_repo='Sunshine'" in moved
      and "LizardByte" not in moved.split("BUA_REGISTRATION_ONLY")[0].split("bua_owner=")[1][:40])
g["_github_repo_moved"] = lambda *a: False
check("unconfirmed move: adapter left as it is", g["_bua_follow_moved_repo"]("Sunshine", real_text) == real_text)
same = real_text.replace("'LizardByte'", "'SunshineStream'")
calls = []
g["_github_repo_moved"] = lambda *a: calls.append(a) or True
check("adapter already on the catalog's repo: no GitHub check",
      g["_bua_follow_moved_repo"]("Sunshine", same) == same and not calls)

fake = tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False)
fake.write("reg() {\n    local bua_owner='LizardByte'\n    local bua_repo='Sunshine'\n"
           '    bua_register v2026.1 github_release "$bua_owner" "$bua_repo" custom "" "" "" v2026.1\n}\n'
           'if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then reg; exit $?; fi\nexit 1\n')
fake.close()
adapters = g["DEV_REGISTRATION_ADAPTERS"]
saved_adapter = adapters.get("Sunshine")
adapters["Sunshine"] = fake.name
g["_github_repo_moved"] = lambda *a: True
snap = g["get_catalog_registration_snapshot"]("Sunshine", use_cache=False)
up = (snap.get("registration") or {}).get("upstream") or {}
check("moved repo: version and upstream recorded from SunshineStream",
      snap.get("supported") and up.get("owner") == "SunshineStream" and up.get("type") == "github_release",
      str(snap)[:300])
g["_github_repo_moved"] = lambda *a: False
real_generic = g["get_generic_catalog_registration_snapshot"]
g["get_generic_catalog_registration_snapshot"] = lambda a: {"supported": True, "registration": {"app_version": "gen"}}
snap = g["get_catalog_registration_snapshot"]("Sunshine", use_cache=False)
check("unconfirmed move: falls back to the catalog as before",
      (snap.get("registration") or {}).get("app_version") == "gen", str(snap)[:300])
g["get_generic_catalog_registration_snapshot"] = real_generic
adapters["Sunshine"] = saved_adapter
os.unlink(fake.name)

class _Response:
    def __init__(self, url): self.url = url
    def geturl(self): return self.url
    def __enter__(self): return self
    def __exit__(self, *a): return False
exec(compile(open(ADDONS + "/bua/updater/bua_updater_overlay.py").read(), "overlay", "exec"), g)  # real _github_repo_moved
real_urlopen = g["urllib"].request.urlopen
g["urllib"].request.urlopen = lambda req, timeout=None: _Response("https://github.com/SunshineStream/Sunshine")
check("redirect to the new repo counts as a move",
      g["_github_repo_moved"]("LizardByte", "Sunshine", "SunshineStream", "Sunshine") is True)
g["urllib"].request.urlopen = lambda req, timeout=None: _Response("https://github.com/LizardByte/Sunshine")
check("no redirect: not a move", g["_github_repo_moved"]("OldOwner", "App", "NewOwner", "App") is False)
def _offline(req, timeout=None):
    raise OSError("offline")
g["urllib"].request.urlopen = _offline
check("offline: not a move, and not remembered",
      g["_github_repo_moved"]("Offline", "App", "New", "App") is False
      and ("offline", "app", "new", "app") not in g["_GITHUB_MOVES"])
g["urllib"].request.urlopen = real_urlopen

# 6. Release files for the right processor (BUA_ASSET_ARCH_V1).
me = g["_machine_arch"]()
other = "aarch64" if me == "x86_64" else "x86_64"
arch = g["_asset_arch"]
check("file names map to processors",
      arch("sunshine-x86_64.AppImage") == "x86_64" and arch("app-linux-amd64.tar.gz") == "x86_64"
      and arch("App-Linux-x64.AppImage") == "x86_64" and arch("sunshine-aarch64.AppImage") == "aarch64"
      and arch("tool_arm64.AppImage") == "aarch64" and arch("Sunshine.AppImage") is None
      and arch("linux64.AppImage") is None, "")
pick = g["_pick_asset_for_machine"]
both = [(f"sunshine-{other}.AppImage", "u-other"), (f"sunshine-{me}.AppImage", "u-me")]
check("several builds: this machine's is chosen, even when listed second", pick(both) == both[1])
check("only another processor's build: nothing chosen", pick([both[0]]) is None)
check("a file named for no processor is used when there's nothing better",
      pick([both[0], ("Sunshine.AppImage", "u-neutral")]) == ("Sunshine.AppImage", "u-neutral"))

class _Json:
    def __init__(self, data): self.data = json.dumps(data).encode()
    def read(self, *a): return self.data
    def __enter__(self): return self
    def __exit__(self, *a): return False
release = {"tag_name": "v2026.914.233613", "assets": [
    {"name": f"sunshine-{other}.AppImage", "browser_download_url": f"https://github.com/SunshineStream/Sunshine/releases/download/v2026.914.233613/sunshine-{other}.AppImage"},
    {"name": f"sunshine-{me}.AppImage", "browser_download_url": f"https://github.com/SunshineStream/Sunshine/releases/download/v2026.914.233613/sunshine-{me}.AppImage"},
]}
real_snapshot, real_urlopen = g["get_catalog_registration_snapshot"], g["urllib"].request.urlopen
g["get_catalog_registration_snapshot"] = lambda app, use_cache=True: {"supported": True, "registration": {
    "app_version": "v2026.914.233613", "update_identity": "v2026.914.233613",
    "upstream": {"type": "github_release", "owner": "SunshineStream", "repo": "Sunshine"}}}
g["urllib"].request.urlopen = lambda req, timeout=None: _Json(release)
resolved = g["resolve_parent_update_asset"]("Sunshine")
check(f"Sunshine's direct update picks the {me} build, not {other}",
      resolved.get("supported") and str(resolved.get("url")).endswith(f"sunshine-{me}.AppImage"), str(resolved)[:300])
release["assets"] = release["assets"][:1]
resolved = g["resolve_parent_update_asset"]("Sunshine")
check("release with only another processor's build: no update, with a reason",
      not resolved.get("supported") and "this machine" in str(resolved.get("error")), str(resolved)[:300])
g["get_catalog_registration_snapshot"], g["urllib"].request.urlopen = real_snapshot, real_urlopen

checker = ADDONS + "/bua/updater/tools/check_binary_arch.py"
codes = {"x86_64": b"\x3e\x00", "aarch64": b"\xb7\x00"}
def elf(machine):
    path = os.path.join(work, "elf-" + machine)
    open(path, "wb").write(b"\x7fELF" + b"\x00" * 14 + codes[machine] + b"\x00" * 64)
    return path
run = lambda path: subprocess.run([sys.executable, checker, path], capture_output=True, text=True)
check("check script accepts this machine's program", run(elf(me)).returncode == 0)
wrong = run(elf(other))
check("check script refuses another processor's program", wrong.returncode == 1 and "not installed" in wrong.stdout,
      wrong.stdout + wrong.stderr)
plain = os.path.join(work, "plain.txt"); open(plain, "w").write("not a program")
check("check script ignores files that aren't programs", run(plain).returncode == 0)
overlay_src = open(ADDONS + "/bua/updater/bua_updater_overlay.py").read()
block = overlay_src.split('if recipe_type == "replace_file":', 1)[1].split('if recipe_type == "replace_archive":', 1)[0]
check("direct-update command runs the check before replacing the file",
      "_ARCH_CHECK" in block and block.index("_ARCH_CHECK") < block.index('mv -f "$TMP" "$TARGET"')
      and g["_ARCH_CHECK"].endswith("/updater/tools/check_binary_arch.py"))

# 7. Translations.
import re
overlay = open(ADDONS + "/bua/updater/bua_updater_overlay.py").read()
keys = set(re.findall(r'\btr\(\s*"([a-z0-9_]+)"', overlay))
tdir = ADDONS + "/bua/updater/translation"
missing = [f"{f}:{k}" for f in os.listdir(tdir) for k in keys if k not in json.load(open(os.path.join(tdir, f)))]
check("every tr() key exists in all languages", not missing, ", ".join(missing[:5]))

shutil.rmtree(work, ignore_errors=True)
print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
