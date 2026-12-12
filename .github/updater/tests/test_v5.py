"""Headless checks for the Updater as it runs from main: update data from
main only, in memory (BUA_CATALOG_FROM_MAIN_V2), latest versions from
latest-versions.json (BUA_LATEST_VERSIONS_V1), adapters and helpers
downloaded on demand (BUA_ADAPTERS_ON_DEMAND_V1), the Switch hash check,
incomplete installs, wrong-processor installs, referenced scripts, moved
repos and the right processor's file for direct updates. run_tests.sh
builds the catalog (BUA_TEST_CATALOG) and picks latest-versions.json
(BUA_TEST_LATEST)."""
import json, os, shutil, subprocess, sys, tempfile, time

from bua_test_env import g, UPDATER, APPS, check, failures, finish, load_updater

ADDONS = "/userdata/system/add-ons"
load_updater()
OVERLAY = os.path.join(UPDATER, "bua_updater_overlay.py")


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
check("catalog names Sunshine's registration adapter",
      bool((g["get_global_manifest_entry"]("Sunshine") or {}).get("registration_adapter")))
after_files = set(os.listdir(cache_dir)) if os.path.isdir(cache_dir) else set()
check("nothing saved on the box", after_files == before_files, str(after_files - before_files))
check("no catalog in app/updater/ and no updater folder on the box",
      not os.path.exists(os.path.join(UPDATER, "catalog/global/global-update-manifest.json"))
      and not os.path.exists(ADDONS + "/bua/updater"))
bad = os.path.join(work, "bad.json")
open(bad, "w").write('{"schema": 1, "apps": "nope"}')
err = use(bad, LATEST)
check("broken catalog: refused with a reason", bool(err) and "not an update catalog" in err, str(err))
check("broken catalog: nothing older used either", g["get_global_manifest_entry"]("Sunshine") is None
      and g["get_dev_registration_adapter"]("Sunshine") is None)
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
adapter_dir = os.path.join(UPDATER, "converted")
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

# BUA_CHECK_FAILED_V1: the add-on's own check failed and the backup check
# gave another kind of version: "couldn't check", never an update.
g["get_registered_version_metadata"] = lambda a: {"app_version": "v1.3.0.2", "update_identity": "github-web:v1.3.0.2:aaa"}
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True, "adapter_error": "timed out",
    "registration": {"app_version": "payload@2026-12-01", "update_identity": "installer:bbb"}}
st = g["_get_release_version_status"]("Assault Cube")
check("own check failed, backup check's version: couldn't check, not an update",
      st.get("status") == "unknown" and st.get("check_failed") and not st.get("needs_update"), str(st)[:200])
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True,
    "registration": {"app_version": "payload@2026-12-01", "update_identity": "installer:bbb"}}
st = g["_get_release_version_status"]("Assault Cube")
check("no own check (backup check is the check): a different version is an update",
      st.get("status") == "update_available", str(st)[:200])
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True, "adapter_error": "timed out",
    "registration": {"app_version": "v1.3.0.3", "update_identity": "github-release:9:ccc"}}
st = g["_get_release_version_status"]("Assault Cube")
check("own check failed but versions can be ordered: newer version is still an update",
      st.get("status") == "update_available", str(st)[:200])
# Recorded by the backup check (own check failed at install), own check works now
recorded = {}
g["get_registered_version_metadata"] = lambda a: {"app_version": "payload@2026-12-01", "update_identity": "payload:ddd"}
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True, "lines": ["x"],
    "registration": {"app_version": "v1.3.0.2", "update_identity": "github-web:v1.3.0.2:aaa"}}
real_generic, real_apply = g["get_generic_catalog_registration_snapshot"], g["apply_install_registration"]
g["apply_install_registration"] = lambda a, lines, registration_source="installer": recorded.update(app=a, src=registration_source) or True
g["get_generic_catalog_registration_snapshot"] = lambda a: {"supported": True, "registration": {"update_identity": "payload:ddd"}}
st = g["_get_release_version_status"]("Assault Cube")
check("recorded by the backup check, installer unchanged: up to date, own version recorded",
      st.get("status") == "current" and recorded.get("src") == "registration_adapter", str(st)[:200] + str(recorded))
g["get_generic_catalog_registration_snapshot"] = lambda a: {"supported": True, "registration": {"update_identity": "payload:eee"}}
recorded.clear()
st = g["_get_release_version_status"]("Assault Cube")
check("recorded by the backup check, installer now installs something else: update",
      st.get("status") == "update_available" and not recorded, str(st)[:200])
# Recorded by a check BUA no longer uses (EGGNOGG+'s itch.io check); now
# the download is the check. Unchanged since the install: up to date.
real_state = g["get_package_state"]
g["get_registered_version_metadata"] = lambda a: {"app_version": "rolling", "update_identity": "itch-eggnogg:111"}
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True,
    "payload_last_modified": "Tue, 25 Nov 2025 02:24:25 GMT",
    "registration": {"app_version": "payload@2025-11-25", "update_identity": "payload:fff"}}
for installed, want, label in (("2026-06-01 12:00:00", "current", "file older than the install: up to date, recorded"),
                               ("2025-11-01 12:00:00", "update_available", "file newer than the install: update")):
    recorded.clear()
    g["get_package_state"] = lambda a, t=installed: {"installed_at": t}
    st = g["_get_release_version_status"]("EGGNOGG+")
    check("old check's version, " + label, st.get("status") == want
          and bool(recorded) == (want == "current"), str(st)[:200] + str(recorded))
# Nothing to download (Amazon Luna on x86): the installer's date decides
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True,
    "installer_date": "2026-11-26 16:35:27 +0000",
    "registration": {"app_version": "installer@2026-11-26", "update_identity": "installer:999"}}
for installed, want, label in (("2026-12-01 12:00:00", "current", "installer older than the install: up to date"),
                               ("2026-11-01 12:00:00", "update_available", "installer newer than the install: update")):
    recorded.clear()
    g["get_package_state"] = lambda a, t=installed: {"installed_at": t}
    st = g["_get_release_version_status"]("Amazon Luna")
    check("old check's version, " + label, st.get("status") == want, str(st)[:200])
# Untracked (no version recorded), but BUA's history says when it was installed
g["get_registered_version_metadata"] = lambda a: {}
g["get_package_state"] = lambda a: {}
real_last = g["get_last_install_date"]
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True,
    "payload_last_modified": "Tue, 25 Nov 2025 02:24:25 GMT",
    "registration": {"app_version": "payload@2025-11-25", "update_identity": "payload:fff"}}
for installed, want, label in (("2026-06-01 12:00:00", "current", "installed after the file: up to date, recorded"),
                               ("2025-11-01 12:00:00", "update_available", "installed before the file: update"),
                               (None, "update_available", "no install date: update")):
    recorded.clear()
    g["get_last_install_date"] = lambda a, t=installed: t
    st = g["_get_release_version_status"]("Desktop")
    check("untracked, " + label, st.get("status") == want and bool(recorded) == (want == "current"),
          str(st)[:200] + str(recorded))
g["get_last_install_date"] = real_last
g["get_registered_version_metadata"] = lambda a: {"app_version": "rolling", "update_identity": "itch-eggnogg:111"}
g["get_package_state"] = lambda a: {"installed_at": "2026-06-01 12:00:00"}
g["get_catalog_registration_snapshot"] = lambda a, use_cache=True: {"supported": True, "adapter_error": "timed out",
    "payload_last_modified": "Tue, 25 Nov 2025 02:24:25 GMT",
    "registration": {"app_version": "payload@2025-11-25", "update_identity": "payload:fff"}}
recorded.clear()
st = g["_get_release_version_status"]("EGGNOGG+")
check("own check failed: the download's date never stands in for it", st.get("check_failed") and not recorded, str(st)[:200])
g["get_package_state"] = real_state
g["get_generic_catalog_registration_snapshot"], g["apply_install_registration"] = real_generic, real_apply
g.update(real)

# No GitHub API calls and no saved installer copies in the code that runs
# on a box (review of #269): overlay, adapters, integrations, tools.
on_box = [os.path.join(r, f) for r, _d, fs in os.walk(UPDATER) for f in fs if f.endswith((".py", ".sh"))]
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
exec(compile(open(OVERLAY).read(), "overlay", "exec"), g)  # undo the stubs above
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
real_get_adapter = g["get_dev_registration_adapter"]
g["get_dev_registration_adapter"] = lambda a: fake.name if a == "Sunshine" else real_get_adapter(a)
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
g["get_dev_registration_adapter"] = real_get_adapter
os.unlink(fake.name)

class _Response:
    def __init__(self, url): self.url = url
    def geturl(self): return self.url
    def __enter__(self): return self
    def __exit__(self, *a): return False
exec(compile(open(OVERLAY).read(), "overlay", "exec"), g)  # real _github_repo_moved
real_urlopen = g["urllib"].request.urlopen
g["urllib"].request.urlopen = lambda req, timeout=None: _Response("https://github.com/SunshineStream/Sunshine")
check("redirect to the new repo counts as a move",
      g["_github_repo_moved"]("LizardByte", "Sunshine", "SunshineStream", "Sunshine") is True)
g["urllib"].request.urlopen = lambda req, timeout=None: _Response("https://github.com/LizardByte/Sunshine")
check("no redirect: not a move", g["_github_repo_moved"]("OldOwner", "App", "NewOwner", "App") is False)
def _offline(req, timeout=None):
    raise OSError("offline")
g["urllib"].request.urlopen = _offline
check("offline: not a move, remembered for this run",
      g["_github_repo_moved"]("Offline", "App", "New", "App") is False
      and g["_GITHUB_MOVES"].get(("offline", "app", "new", "app")) is False)
asked = []
g["urllib"].request.urlopen = lambda req, timeout=None: asked.append(req) or _offline(req)
check("offline: the same repo isn't asked again this run",
      g["_github_repo_moved"]("Offline", "App", "New", "App") is False and not asked)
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
use(CATALOG, LATEST)  # the overlay was reloaded above: download the update data again
real_snapshot, real_names = g["get_catalog_registration_snapshot"], g["release_asset_names"]
g["get_catalog_registration_snapshot"] = lambda app, use_cache=True: {"supported": True, "registration": {
    "app_version": sun_tag, "update_identity": sun_tag,
    "upstream": {"type": "github_release", "owner": "SunshineStream", "repo": "Sunshine"}}}
# The release page lists the ARM build first, as Sunshine's does
g["release_asset_names"] = lambda o, r, t: [a["name"] for a in release["assets"]]
resolved = g["resolve_parent_update_asset"]("Sunshine")
check(f"Sunshine's direct update picks the {me} build, not {other}",
      resolved.get("supported") and str(resolved.get("url")).endswith(f"sunshine-{me}.AppImage"), str(resolved)[:300])
check("direct update URL is the release from latest-versions.json",
      f"/releases/download/{sun_tag}/" in str(resolved.get("url")), str(resolved.get("url")))
release["assets"] = release["assets"][:1]
resolved = g["resolve_parent_update_asset"]("Sunshine")
check("release with only another processor's build: no update, with a reason",
      not resolved.get("supported") and "this machine" in str(resolved.get("error")), str(resolved)[:300])
g["get_catalog_registration_snapshot"], g["release_asset_names"] = real_snapshot, real_names

checker = os.path.join(UPDATER, "tools", "check_binary_arch.py")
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
overlay_src = open(OVERLAY).read()
block = overlay_src.split('if recipe_type == "replace_file":', 1)[1].split('if recipe_type == "replace_archive":', 1)[0]
check("direct-update command runs the check before replacing the file",
      "_ARCH_CHECK" in block and block.index("_ARCH_CHECK") < block.index('mv -f "$TMP" "$TARGET"')
      and g["_ARCH_CHECK"] == os.path.join(g["UPDATER_DIR"], "tools", "check_binary_arch.py"))

# Adapter helpers that used to ask the GitHub API now read GitHub's web
# pages; checked here against canned pages.
import contextlib, io, urllib.request as _ur
class _Page:
    def __init__(self, url, body): self.url, self.body = url, body.encode()
    def geturl(self): return self.url
    def read(self, *a): return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False
def run_helper(name, pages):
    real = _ur.urlopen
    seen = []
    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        seen.append(url)
        for prefix, (final, body) in pages.items():
            if url.startswith(prefix):
                return _Page(final, body)
        raise OSError("unexpected " + url)
    _ur.urlopen = fake
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(open(os.path.join(UPDATER, "catalog", name)).read(), name, "exec"), {"__name__": "__main__"})
    finally:
        _ur.urlopen = real
    return out.getvalue().split(), seen
mc_arch = "x86_64" if me == "x86_64" else "arm64"
mc_other = "arm64" if me == "x86_64" else "x86_64"
base = "https://github.com/minecraft-linux/appimage-builder/releases"
page = "".join(f'<a href="/minecraft-linux/appimage-builder/releases/download/v1.2.3/{n}">x</a>'
               for n in (f"Launcher-{mc_other}.AppImage", f"Launcher-bookworm-{mc_arch}.AppImage",
                         f"Launcher-{mc_arch}.AppImage"))
out, seen = run_helper("minecraft_bedrock_identity.py", {
    base + "/latest": (base + "/tag/v1.2.3", ""),
    base + "/expanded_assets/v1.2.3": (base + "/expanded_assets/v1.2.3", page)})
check("Minecraft Bedrock helper: tag and this machine's AppImage from the web pages",
      out[:1] == ["v1.2.3"] and f":Launcher-{mc_arch}.AppImage:" in (out[1] if len(out) > 1 else ""), str(out))
check("Minecraft Bedrock helper: no API call", not any("api.github.com" in u for u in seen), str(seen))
sha = "0123456789abcdef0123456789abcdef01234567"
out, seen = run_helper("nvidia_clocker_identity.py", {
    "https://github.com/nicolai-6/batocera-nvidia-clocker/commits/main.atom":
        ("x", f"<feed><entry><id>tag:github.com,2008:Grit::Commit/{sha}</id></entry></feed>")})
check("NVIDIA Clocker helper: newest commit from the branch feed, no API call",
      out == ["rolling", f"github-branch:nicolai-6:batocera-nvidia-clocker:main:{sha}"]
      and not any("api.github.com" in u for u in seen), str(out))

# 7. Helper files are downloaded only when used.
exec(compile(open(OVERLAY).read(), "overlay", "exec"), g)
g["run_hooks"] = lambda *a, **k: None
use(CATALOG, LATEST)
mc = g["get_global_manifest_entry"]("Minecraft") or {}
helpers = mc.get("adapter_files") or []
check("catalog lists the Minecraft adapter's helper files", len(helpers) >= 3, str(helpers))
before = [h for h in helpers if os.path.exists(os.path.join(g["UPDATER_DIR"], h))]
path = g["get_dev_registration_adapter"]("Minecraft")
after = [h for h in helpers if os.path.exists(os.path.join(g["UPDATER_DIR"], h))]
check("helpers not there until needed, then downloaded with the adapter",
      not before and after == helpers and bool(path), f"{before} -> {after}")
text = open(path).read()
check("adapter still names its helpers by the old package path (rewritten when it runs)",
      "/userdata/system/add-ons/bua/updater/catalog/" in text)

# 8. A program a direct update replaced, built for another processor (BUA_WRONG_ARCH_INSTALL_V1).
recipes = json.load(open(os.path.join(UPDATER, "catalog/global/app-update-recipes.json")))["apps"]
target = recipes["Sunshine"]["target"]
had_target_dir = os.path.isdir(os.path.dirname(target))
check("test box has no real Sunshine", not had_target_dir)
os.makedirs(os.path.dirname(target), exist_ok=True)
try:
    open(target, "wb").write(b"\x7fELF" + b"\x00" * 14 + codes[other] + b"\x00" * 64)
    wrong = g["get_wrong_arch_install"]("Sunshine")
    check(f"{other} Sunshine on {me}: found", wrong == {"file": target, "built_for": other}, str(wrong))
    g["_get_release_version_status"] = lambda app: {
        "status": "current", "needs_update": False, "installed_version": "v1",
        "latest_version": "v1", "latest_source": "test", "latest_update_identity": "v1"}
    g["get_installer_change"] = lambda app: None
    st = g["get_app_version_status"]("Sunshine")
    check("offered as an update", st.get("status") == "update_available" and st.get("wrong_arch"), str(st)[:200])
    cmd, err = g["build_parent_update_command"]("Sunshine", st)
    check("update reinstalls with Sunshine's installer (it picks this machine's build)",
          cmd == APPS["Sunshine"] and g["UPDATE_METHODS"].get("Sunshine") == "reinstall", f"{cmd} {err}")
    scan = g["_UpdaterScanState"](["Sunshine"])
    g["UpdaterScreen"]._scan_selected(scan, ["Sunshine"], use_cache=False)
    item = next((i for i in scan.items if i[0] == "Sunshine"), None)
    check("Updater shows 'Built for another processor', ticked",
          item is not None and item[1] == "Built for another processor" and scan.selected.get("Sunshine")
          and other in item[3], str(item) + " " + str(scan.selected))
    open(target, "wb").write(b"\x7fELF" + b"\x00" * 14 + codes[me] + b"\x00" * 64)
    check("this machine's build: not flagged", g["get_wrong_arch_install"]("Sunshine") is None)
    open(target, "w").write("#!/bin/sh\n")
    check("not a program: not flagged", g["get_wrong_arch_install"]("Sunshine") is None)
    check("app without an executable recipe: never flagged", g["get_wrong_arch_install"]("Switch") is None)
finally:
    if not had_target_dir:
        shutil.rmtree(os.path.dirname(target), ignore_errors=True)
exec(compile(open(OVERLAY).read(), "overlay", "exec"), g)  # undo the stubs above
g["run_hooks"] = lambda *a, **k: None

# 9. Translations.
import re
overlay = open(OVERLAY).read()
keys = set(re.findall(r'\btr\(\s*"([a-z0-9_]+)"', overlay))
tdir = os.path.join(UPDATER, "translation")
missing = [f"{f}:{k}" for f in os.listdir(tdir) for k in keys if k not in json.load(open(os.path.join(tdir, f)))]
check("every tr() key exists in all languages", not missing, ", ".join(missing[:5]))

shutil.rmtree(work, ignore_errors=True)
finish()
