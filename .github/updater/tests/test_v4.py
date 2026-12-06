"""Headless checks from updater v4 (no installer swap, adapter matching by
name, stale-adapter guard, adapter-only copies), for the Updater as it runs
from main."""
import json, os, re, subprocess, sys, tempfile

from bua_test_env import g, UPDATER, APPS, check, failures, finish, load_updater

load_updater()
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

# 2. Adapter matching by name only (the catalog names each app's adapter).
entry = lambda a: g["get_global_manifest_entry"](a) or {}
wrong = [a for a in ("Jellyfin", "Emby", "CasaOS", "UmbrelOS", "Arr-In-One", "Arr-In-One Downloaders",
                     "Alpine XFCE (Webtop)", "Arch KDE (Webtop)", "Ubuntu MATE (Webtop)", "RunImage Desktop")
         if entry(a).get("registration_adapter")]
check("docker apps and RunImage Desktop have no adapter", not wrong, ", ".join(wrong))
sun = g["get_dev_registration_adapter"]("Sunshine")
check("Sunshine's adapter downloaded on demand into this run's folder",
      bool(sun) and sun.startswith(g["UPDATER_DIR"]) and sun.endswith("sunshine/sunshine.sh"), str(sun))
print("   apps with a registration adapter:",
      sum(1 for a in APPS if entry(a).get("registration_adapter")))

# 3. A trimmed copy refuses to act as an installer.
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
real_adapter, real_generic = g["get_dev_registration_adapter"], g["get_generic_catalog_registration_snapshot"]
g["get_dev_registration_adapter"] = lambda a: fake.name if a == "Sunshine" else real_adapter(a)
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
g["get_dev_registration_adapter"], g["get_generic_catalog_registration_snapshot"] = real_adapter, real_generic
os.unlink(fake.name)

# 6. Reinstall updates go through the same hook, so they run the real installer too.
cmd, _ = g["build_parent_update_command"]("Sunshine", {"installer_changed": True})
check("reinstall update runs Sunshine's current installer",
      g["_hook_wrap_install"]("Sunshine", cmd)[0] == APPS["Sunshine"] and "sunshine/sunshine.sh" in cmd)

# 7. Translations: every tr() key in the overlay exists in every language.
import re
overlay = open(os.path.join(UPDATER, "bua_updater_overlay.py")).read()
keys = set(re.findall(r'\btr\(\s*"([a-z0-9_]+)"', overlay))
tdir = os.path.join(UPDATER, "translation")
missing = [f"{f}:{k}" for f in os.listdir(tdir) for k in keys if k not in json.load(open(os.path.join(tdir, f)))]
check("every tr() key exists in all languages", not missing, ", ".join(missing[:5]))

finish()
