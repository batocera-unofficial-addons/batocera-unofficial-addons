"""Headless checks for updater package v4 (no installer swap, adapter
matching by name, stale-adapter guard, adapter-only copies)."""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
import pygame  # noqa: F401  (stand-in)

g = {"__name__": "bua_test", "__file__": "bua_installerx86.py"}
exec(compile(open(os.path.join(HERE, "bua_installerx86.py")).read(), "bua_installerx86.py", "exec"), g)
g["run_hooks"] = lambda *a, **k: None
assert g["load_updater_package"]("/userdata/system/add-ons/bua/updater/bua_updater_overlay.py")
if os.environ.get("BUA_APPS_JSON"):  # the checkout's app list, not main's
    g["APPS_JSON_URL"] = "file://" + os.path.abspath(os.environ["BUA_APPS_JSON"])
g["load_app_tables"]()
APPS = g["APPS"]
# The update data the Updater downloads from BUA's main: here, local files.
g["REPO_CATALOG_URL"] = "file://" + os.environ["BUA_TEST_CATALOG"]
g["LATEST_VERSIONS_URL"] = "file://" + os.environ["BUA_TEST_LATEST"]
assert g["refresh_update_data"](timeout=5) is None
failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        failures.append(name)


print("apps in BUA list:", len(APPS))

# 1. The install hook never changes the command, for every app.
changed = []
for app, cmd in APPS.items():
    new_cmd, setup = g["_hook_wrap_install"](app, cmd)
    if new_cmd != cmd:
        changed.append(app)
    if "BUA_REGISTRATION_FILE" not in setup or "bua_register" not in setup:
        changed.append(app + " (no registration setup)")
check("install hook runs every app's own installer", not changed, ", ".join(changed[:5]))
check("uninstall jobs untouched", g["_hook_wrap_install"]("Sunshine (Uninstall)", "x") == ("x", ""))

# 2. Adapter matching by name only.
adapters = g["DEV_REGISTRATION_ADAPTERS"]
wrong = [a for a in ("Jellyfin", "Emby", "CasaOS", "UmbrelOS", "Arr-In-One", "Arr-In-One Downloaders",
                     "Alpine XFCE (Webtop)", "Arch KDE (Webtop)", "Ubuntu MATE (Webtop)", "RunImage Desktop")
         if a in adapters]
check("docker apps and RunImage Desktop have no adapter", not wrong, ", ".join(wrong))
check("Sunshine still has its adapter", "sunshine/sunshine.sh" in adapters.get("Sunshine", ""))
print("   apps with a registration adapter:", len(adapters))

# 3. A trimmed copy refuses to act as an installer.
sun = adapters["Sunshine"]
p = subprocess.run(["bash", sun], capture_output=True, text=True, timeout=20)
check("adapter run as installer exits 1 and installs nothing",
      p.returncode == 1 and "not an installer" in p.stderr, p.stderr[-200:])

# 4. Install job flow: real installer registering itself -> package state.
state_file = "/userdata/system/add-ons/bua_packages.json"
if os.path.exists(state_file):
    os.unlink(state_file)
app = "7zip"
cmd, setup = g["_hook_wrap_install"](app, "bua_register 1.2.3 github_release ip7z 7zip custom '' '' '' id-123")
job = subprocess.run(["bash", "-c", setup + "\n" + cmd], capture_output=True, text=True, timeout=30)
regfile = g["_REGISTRATION_FILES"][app]
written = open(regfile).read() if os.path.exists(regfile) else ""
check("bua_register writes to the registration file, not stdout",
      "__BUA_REGISTER__" in written and "__BUA_REGISTER__" not in job.stdout, job.stdout[-200:] + job.stderr[-200:])
g["_hook_job_finished"](app, True)
st = g["get_package_state"](app)
check("finished install records the version", st.get("app_version") == "1.2.3", json.dumps(st)[:200])

# 5. Stale adapter guard.
mm = g["_bua_adapter_repo_mismatch"]
entry = g["get_global_manifest_entry"]("Sunshine") or {}
print("   catalog says Sunshine installer uses:", entry.get("github_owner"), entry.get("github_repo"))
check("Sunshine adapter (LizardByte) flagged as stale",
      bool(mm("Sunshine", {"owner": "LizardByte", "repo": "Sunshine"})))
check("same repo is not flagged", mm("Sunshine", {"owner": "SunshineStream", "repo": "sunshine"}) is None)
check("unparsed catalog repo is not flagged", mm("OpenRA", {"owner": "OpenRA", "repo": "OpenRA"}) is None)

fake = tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False)
fake.write('if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then\n'
           '  bua_register v0.23 github_release LizardByte Sunshine custom "" "" "" old-id; exit $?\nfi\nexit 1\n')
fake.close()
real_adapter, real_generic = adapters["Sunshine"], g["get_generic_catalog_registration_snapshot"]
adapters["Sunshine"] = fake.name
g["get_generic_catalog_registration_snapshot"] = lambda a: {
    "supported": True, "app": a, "source": "catalog",
    "registration": {"app_version": "v2026.1", "update_identity": "new-id"}}
snap = g["get_catalog_registration_snapshot"]("Sunshine", use_cache=False)
check("stale adapter -> version from the current installer's catalog entry",
      snap.get("registration", {}).get("app_version") == "v2026.1", json.dumps(snap)[:300])
g["get_generic_catalog_registration_snapshot"] = lambda a: {"supported": False, "error": "none"}
snap = g["get_catalog_registration_snapshot"]("Sunshine", use_cache=False)
check("stale adapter and no catalog identity -> nothing recorded",
      not snap.get("supported") and "LizardByte" in str(snap.get("error")), json.dumps(snap)[:300])

open(fake.name, "w").write('if [[ "${BUA_REGISTRATION_ONLY:-0}" == "1" ]]; then echo boom; exit 3; fi\nexit 1\n')
g["get_generic_catalog_registration_snapshot"] = lambda a: {
    "supported": True, "app": a, "registration": {"app_version": "v9"}}
snap = g["get_catalog_registration_snapshot"]("Sunshine", use_cache=False)
check("failing adapter -> catalog fallback", snap.get("registration", {}).get("app_version") == "v9",
      json.dumps(snap)[:300])
adapters["Sunshine"], g["get_generic_catalog_registration_snapshot"] = real_adapter, real_generic
os.unlink(fake.name)

# 6. Reinstall updates go through the same hook, so they run the real installer too.
cmd, _ = g["build_parent_update_command"]("Sunshine", {"installer_changed": True})
check("reinstall update runs Sunshine's current installer",
      g["_hook_wrap_install"]("Sunshine", cmd)[0] == APPS["Sunshine"] and "sunshine/sunshine.sh" in cmd)

# 7. Translations: every tr() key in the overlay exists in every language.
import re
overlay = open("/userdata/system/add-ons/bua/updater/bua_updater_overlay.py").read()
keys = set(re.findall(r'\btr\(\s*"([a-z0-9_]+)"', overlay))
tdir = "/userdata/system/add-ons/bua/updater/translation"
missing = [f"{f}:{k}" for f in os.listdir(tdir) for k in keys if k not in json.load(open(os.path.join(tdir, f)))]
check("every tr() key exists in all languages", not missing, ", ".join(missing[:5]))

print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
