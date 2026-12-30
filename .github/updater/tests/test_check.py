"""The Updater's check: an add-on is offered an update when its script
fingerprint or a source id differs from what its install saved, unless it
was installed after that appeared. Loaded through BUA's own loader from
this checkout; the saved installs and the install times are stand-ins."""
import json
import os
import tempfile
import time

work = tempfile.mkdtemp(prefix="sbua-check-")
os.environ["BUA_PACKAGE_STATE_FILE"] = os.path.join(work, "updater.json")

from bua_test_env import g, APPS, UPDATER, check, finish, load_updater  # noqa: E402

load_updater()
updates = g["_UPDATES"]
check("updates.json has every add-on in the app list", set(APPS) <= set(updates),
      str(sorted(set(APPS) - set(updates)))[:200])

# A made-up add-on, so the checks don't depend on today's releases
APP = "Test Add-on"
SRC = "github someone/thing"
NOW = time.time()


def iso(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def local(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


installed_at = {"value": None}
g["get_last_install_date"] = lambda name: installed_at["value"]
g["APPS"][APP] = "curl -L https://example.invalid/test.sh | bash"


def setup(saved=None, installed=None, script_since=NOW - 86400, source_since=NOW - 86400,
          flatpaks=None, keeps=True):
    updates[APP] = {"script": "new-script", "script_since": iso(script_since), "keeps_settings": keeps,
                    "sources": {SRC: {"id": "new-id", "label": "v2", "since": iso(source_since)}}}
    if flatpaks:
        updates[APP]["flatpaks"] = flatpaks
    installed_at["value"] = local(installed) if installed else None
    state = {"_schema": 2, "packages": {APP: saved} if saved is not None else {}}
    json.dump(state, open(os.environ["BUA_PACKAGE_STATE_FILE"], "w"))


def run(flatpak_updates=()):
    found = g["check_app"](APP, set(flatpak_updates))
    return found, g["describe"](found)


old = {"script": "old-script", "fingerprint": g["_FINGERPRINT"], "sources": {SRC: "old-id"}}
current = {"script": "new-script", "fingerprint": g["_FINGERPRINT"], "sources": {SRC: "new-id"}}

setup(current, installed=NOW - 3 * 86400)
found, (status, needs, _d) = run()
check("saved = current: up to date", not needs and not found["script"] and not found["releases"], status)

setup(dict(current, script="old-script"), installed=NOW - 3 * 86400)
found, (status, needs, _d) = run()
check("script changed after the install: offered", needs and found["script"] and not found["releases"], status)

setup(dict(old, script="new-script"), installed=NOW - 3 * 86400)
found, (status, needs, _d) = run()
check("new release after the install: offered with its label",
      needs and found["releases"] == ["v2"] and "v2" in status, status)

setup(old, installed=NOW - 3600, script_since=NOW - 86400, source_since=NOW - 86400)
found, (status, needs, _d) = run()
check("installed after both appeared: not offered", not needs, status)
check("... and what it has is saved", g["get_package_state"](APP).get("sources") == {SRC: "new-id"}
      and g["get_package_state"](APP).get("script") == "new-script")

setup(old, installed=NOW - 86400 + 60, source_since=NOW - 86400)
found, _ = run()
check("installed within minutes of a release: still offered (cached download)", found["releases"] == ["v2"])

setup(None, installed=None)
found, (status, needs, _d) = run()
check("nothing saved, no install time: not offered", not needs, status)
check("... and current values are saved", g["get_package_state"](APP).get("script") == "new-script")

setup(None, installed=NOW - 3 * 86400)
found, (status, needs, _d) = run()
check("installed before this Updater, release since: offered", needs and found["releases"] and found["script"])
check("... and nothing saved yet", g["get_package_state"](APP) == {})

setup(dict(current, installed_at="2020-01-01 00:00:00"), installed=NOW - 3 * 86400,
      flatpaks=["org.example.App"])
found, (status, needs, _d) = run({"org.example.App"})
cmd = g["update_command"](APP, found)
check("only the Flatpak changed: offered, updated with flatpak update",
      needs and cmd == "flatpak update -y --noninteractive org.example.App", cmd)

# A Flatpak check that fails
answers, asked = {}, []


def fake_flatpak(cmd, **_kwargs):
    key = (cmd[1], "--user" if "--user" in cmd else "--system")
    asked.append(key)
    answer = answers.get(key, "")
    if isinstance(answer, list):
        answer = answer.pop(0) if len(answer) > 1 else answer[0]
    if isinstance(answer, Exception):
        raise answer
    failed = answer is None
    return type("Done", (), {"returncode": int(failed), "stdout": answer or "", "stderr": "no network" if failed else ""})()


import subprocess  # noqa: E402
real_run, real_sleep = subprocess.run, time.sleep
subprocess.run, time.sleep = fake_flatpak, lambda _seconds: None
for label, given, want in (
        ("works", {("list", "--system"): "a.A\nb.B", ("remote-ls", "--system"): "b.B"}, ({"b.B"}, set())),
        ("fails", {("list", "--system"): "a.A", ("remote-ls", "--system"): None}, (set(), {"a.A"})),
        ("works the second time", {("list", "--system"): "a.A", ("remote-ls", "--system"): [None, "a.A"]}, ({"a.A"}, set())),
        ("fails where nothing is installed", {("list", "--system"): "a.A", ("remote-ls", "--user"): None}, (set(), set())),
        ("no flatpak", {("list", "--system"): FileNotFoundError("flatpak"), ("list", "--user"): FileNotFoundError("flatpak")},
         (set(), set()))):
    answers.clear()
    answers.update(given)
    got = g["_flatpak_updates"]()
    check(f"Flatpak check, {label}", got == want, str(got))
subprocess.run, time.sleep = real_run, real_sleep
setup(dict(current), installed=NOW - 3 * 86400, flatpaks=["org.example.App"])
found = g["check_app"](APP, set(), {"org.example.App"})
status, needs, _d = g["describe"](found)
check("a Flatpak that couldn't be checked: said so, not offered, not up to date",
      not needs and status == g["tr"]("updater_flatpak_unchecked", "") and status != g["tr"]("updater_up_to_date", ""), status)

setup(dict(old), installed=NOW - 3 * 86400, flatpaks=["org.example.App"])
found, _ = run({"org.example.App"})
check("script and Flatpak changed: the installer runs", g["update_command"](APP, found) == g["APPS"][APP])

setup(old, installed=NOW - 3 * 86400, keeps=False)
found, (status, needs, detail) = run()
check("may reset settings: offered with a warning", needs and detail, detail)

updates.pop(APP)
found, (status, needs, _d) = run()
check("not in updates.json: not tracked, not offered", not found["tracked"] and not needs)

# The installer's download is tried again
retry = lambda download: ('TMPSCRIPT=$(mktemp); ' + g["download_with_retries"](download)
                          + 'if [ -s "$TMPSCRIPT" ]; then bash "$TMPSCRIPT"; else exit 1; fi')
check("a download without curl isn't given curl's options", "$net" not in g["download_with_retries"]("wget -O- u"))
import shutil  # noqa: E402
import subprocess  # noqa: E402
if os.name != "nt" and shutil.which("bash"):
    fake = os.path.join(work, "bin")
    os.makedirs(fake)
    with open(os.path.join(fake, "curl"), "w") as fh:   # fails until it's asked for IPv4
        fh.write('#!/bin/bash\n[ "$1" = -4 ] || { echo half; exit 56; }\necho "echo got \\$1 $*"\n')
    with open(os.path.join(fake, "sleep"), "w") as fh:
        fh.write("#!/bin/bash\n")
    for name in ("curl", "sleep"):
        os.chmod(os.path.join(fake, name), 0o755)
    env = dict(os.environ, PATH=fake + ":" + os.environ["PATH"])
    ran = subprocess.run(["bash", "-c", retry("curl -Ls https://example.invalid/a.sh")],
                         env=env, capture_output=True, text=True)
    check("a dropped download is tried again, and half a script never runs",
          ran.stdout.startswith("got") and "-4 -Ls https://example.invalid/a.sh" in ran.stdout and "half" not in ran.stderr + ran.stdout,
          ran.stdout + ran.stderr)
    os.remove(os.path.join(fake, "curl"))
    with open(os.path.join(fake, "curl"), "w") as fh:
        fh.write("#!/bin/bash\nexit 6\n")
    os.chmod(os.path.join(fake, "curl"), 0o755)
    ran = subprocess.run(["bash", "-c", retry("curl -L u")], env=env, capture_output=True, text=True)
    check("no download at all is a failure", ran.returncode != 0 and not ran.stdout)

# The command a job runs: "| sh" installers are downloaded like the others
ran_jobs = []


class FakeRunner:
    done, proc = False, None

    def run(self, cmd):
        ran_jobs.append(cmd)

    def kill(self):
        ran_jobs.append("killed")


real_runner, g["Runner"] = g["Runner"], FakeRunner


def job_command(install):
    g["RunListScreen"]([("Job", install)]).start_next()
    return ran_jobs[-1]


if os.name != "nt" and shutil.which("bash"):
    for shell in ("sh", "bash"):
        ran = subprocess.run(["bash", "-c", job_command(f"curl -fsSL https://example.invalid/a.sh | {shell}")],
                             env=env, capture_output=True, text=True)
        check(f"curl | {shell}: a failed download fails the job", ran.returncode != 0, ran.stdout + ran.stderr)
    script = os.path.join(work, "args.sh")
    with open(script, "w") as fh:
        fh.write('echo "args: $*"\nexit 3\n')
    for install, args in ((f"curl -fsSL file://{script} | sh", ""),
                          (f"curl -fsSL file://{script} | sh -s -- --a b", "--a b"),
                          (f"curl -fsSL file://{script} | bash -s -- --a b", "--a b")):
        ran = subprocess.run(["bash", "-c", job_command(install)], capture_output=True, text=True)
        check(f"{install.split('|')[1].strip()}: runs with its arguments and exit code",
              ran.returncode == 3 and f"args: {args}\n" in ran.stdout, ran.stdout + ran.stderr)

# B on a running job: stopped, and the hooks hear it failed
heard, real_hooks, real_pop = [], g["run_hooks"], g["pop_screen"]
g["run_hooks"] = lambda *args: heard.append(args)
g["pop_screen"] = lambda: heard.append("closed")
running = g["RunListScreen"]([("Job", "true")])
running.start_next()
running.cancel()
check("a cancelled job ends as failed", ran_jobs[-1] == "killed" and heard == [("job_finished", "Job", False), "closed"], str(heard))
heard.clear()
running.all_finished = True
running.cancel()
check("leaving after the last job isn't a failure", heard == ["closed"], str(heard))
g["run_hooks"], g["pop_screen"], g["Runner"] = real_hooks, real_pop, real_runner

# The Updater's own downloads: the last try is over IPv4
request = g["urllib"].request
real_open, real_ipv4, real_waits = request.urlopen, g["_open_ipv4"], g["UPDATER_RETRY_WAITS"]
tries = []


def reset(*_args, **_kwargs):
    tries.append("any")
    raise ConnectionResetError(104, "Connection reset by peer")


def over_ipv4(*_args, **_kwargs):
    import io
    tries.append("IPv4")
    return io.BytesIO(b"data")


request.urlopen, g["_open_ipv4"], g["UPDATER_RETRY_WAITS"] = reset, over_ipv4, (0, 0)
try:
    data = g["updater_read_url"]("https://example.invalid/x", 100)
except Exception as exc:
    data = exc
request.urlopen, g["_open_ipv4"], g["UPDATER_RETRY_WAITS"] = real_open, real_ipv4, real_waits
tries_updater, tries = tries, []
request.urlopen, g["_open_ipv4"] = reset, over_ipv4
real_sleep, time.sleep = time.sleep, lambda _seconds: None
try:
    listed_data = g["fetch_url_with_retry"]("https://example.invalid/x", {})
    single = len(tries)
    g["fetch_url_with_retry"]("https://example.invalid/x", {}, retries=0)
except ConnectionResetError:
    pass
request.urlopen, g["_open_ipv4"], time.sleep = real_open, real_ipv4, real_sleep
check("... for the add-on list too", listed_data == b"data" and tries[:single] == ["any", "any", "IPv4"], str(tries))
check("... but a single try isn't IPv4 only", tries[single:] == ["any"], str(tries))
tries = tries_updater
check("dropped connections: the last try uses IPv4", data == b"data" and tries == ["any", "any", "IPv4"], f"{data} {tries}")

# Install hooks
setup({"installed_at": "2020-01-01 00:00:00"}, installed=NOW - 3 * 86400)
g["_hook_job_finished"](APP, True)
saved = g["get_package_state"](APP)
check("a successful install saves the fingerprint and source ids",
      saved.get("script") == "new-script" and saved.get("sources") == {SRC: "new-id"}, str(saved))
check("... keeps installed_at, sets updated_at",
      saved.get("installed_at") == "2020-01-01 00:00:00" and saved.get("updated_at"))
g["_hook_job_finished"](APP + " (Uninstall)", False)
check("a failed uninstall keeps it", g["get_package_state"](APP) != {})
g["_hook_job_finished"](APP + " (Uninstall)", True)
check("an uninstall forgets it", g["get_package_state"](APP) == {})

# Uninstalled with its saves kept: its folder is no install
g["HISTORY_FILE"] = os.path.join(work, "history.json")
root, g["ADDONS_ROOT"] = g["ADDONS_ROOT"], os.path.join(work, "kept")
os.makedirs(os.path.join(work, "kept", "testkept"))
setup(dict(current))
updates[APP]["folder"] = "testkept"
listed = lambda: APP in g["UpdaterScreen"]._installed_apps(None)
check("an empty folder is no install", not listed())
g["_hook_job_finished"](APP + " (Uninstall)", True)
check("an uninstall that left nothing leaves no note", APP not in g["load_history"]())
open(os.path.join(work, "kept", "testkept", "save.dat"), "w").close()
check("a folder with files is an install", listed())
g["mark_installed"](APP, True)
g["mark_uninstalled"](APP)
g["_hook_job_finished"](APP + " (Uninstall)", True)
check("uninstalled with files kept: not an install", not listed() and not g["is_installed"](APP))
g["mark_installed"](APP, False)
check("... nor after a failed install", not listed())
g["mark_installed"](APP, True)
check("... until it's installed again", listed())
g["ADDONS_ROOT"] = root

setup(dict(old), installed=NOW + 400 * 86400)
check("an install date in the future doesn't hide updates", run()[1][1])

config = json.load(open(os.path.join(UPDATER, "config.json"), encoding="utf-8"))
check("saved installs have a file of their own", not config["state_file"].endswith("bua_packages.json"))

# Fingerprints made another way aren't compared
setup(dict(old), installed=None)
g["_FINGERPRINT"] += 1
found, _ = run()
check("fingerprints made another way: no script update", not found["script"] and found["releases"] == ["v2"])
g["_FINGERPRINT"] -= 1

# Broken installs
addons = os.path.join(work, "add-ons")
g["ADDONS_ROOT"] = addons
shown = []
real_push = g["push_screen"]
g["push_screen"] = shown.append
g["is_installed"] = lambda name: name == APP


def broken(saved, keeps=True):
    setup(saved, installed=NOW - 3600, keeps=keeps)
    updates[APP]["addon_dirs"] = ["testapp"]


broken(dict(current))
os.makedirs(os.path.join(addons, "testapp", "empty"))
found, (status, needs, detail) = run()
check("installed but no files: offered, not ticked", needs and found["missing"] and not g["ticked"](found), status)
check("... names the folder and reinstalls", "testapp" in detail and g["update_command"](APP, found) == g["APPS"][APP])
broken(None)
run()
check("... and nothing is saved", g["get_package_state"](APP) == {})
g["_hook_job_finished"](APP, True)
check("an install that left no files is reported, not saved",
      len(shown) == 1 and g["get_package_state"](APP) == {}, str(shown))

here = g["platform"].machine().lower()
elf = {"x86_64": b"\x3e\x00", "aarch64": b"\xb7\x00"}
g["platform"].machine = lambda: "x86_64"


def appimage(processor):
    with open(os.path.join(addons, "testapp", "Test.AppImage"), "wb") as fh:
        fh.write(b"\x7fELF" + b"\0" * 14 + elf[processor] + b"\0" * 8)


appimage("x86_64")
broken(dict(current))
found, (status, needs, _d) = run()
check("files there, right processor: up to date", not needs, status)
g["_hook_job_finished"](APP, True)
check("an install that left files is saved", len(shown) == 1 and g["get_package_state"](APP).get("script") == "new-script")
appimage("aarch64")
broken(dict(current))
found, (status, needs, detail) = run()
check("an AppImage for another processor: offered and ticked", needs and g["ticked"](found) and "aarch64" in detail, status)
broken(dict(current), keeps=False)
found, _ = run()
check("... not ticked when it may reset settings", not g["ticked"](found))
g["platform"].machine = lambda: here
g["push_screen"] = real_push
g["ADDONS_ROOT"] = "/userdata/system/add-ons"

# Favorites and play counts survive an installer that makes its entry again
ports = os.path.join(work, "gamelist.xml")
g["PORTS_GAMELIST"] = ports
kept_entry = "<game><path>./Other.sh</path><name>Other</name><playcount>3</playcount></game>"
first = ("<?xml version='1.0' encoding='utf-8'?>\n<gameList><!-- mine -->" + kept_entry
         + "<game><path>./Test.sh</path><name>Test</name><favorite>true</favorite><playcount>7</playcount></game></gameList>")


def job(after, name=APP, success=False):
    open(ports, "w", encoding="utf-8").write(first)
    cmd, extra = g["_hook_before_install"](name, "the command")
    if after is not None:
        open(ports, "w", encoding="utf-8").write(after)
    g["_hook_job_finished"](name, success)
    return cmd == "the command" and not extra, open(ports, encoding="utf-8").read()


same, text = job("<gameList><!-- mine -->" + kept_entry + "<game><path>./Test.sh</path><name>Tést</name></game></gameList>")
check("an entry made again gets its favorite and play count back",
      same and "<favorite>true</favorite><playcount>7</playcount>" in text and "Tést" in text, text)
check("... the rest of the list is as it was", kept_entry in text and "<!-- mine -->" in text and text.count("<game>") == 2, text)
check("a list the job left alone isn't written", job(None)[1] == first)
gone = "<gameList>" + kept_entry + "</gameList>"
check("an entry that's gone stays gone", job(gone)[1] == gone)
check("an uninstall puts nothing back", job(gone, APP + " (Uninstall)", False)[1] == gone)
check("a broken list is left alone", job("<gameList><game>")[1] == "<gameList><game>")
g["PORTS_GAMELIST"] = os.path.join(work, "none.xml")
check("no Ports list: the job runs as usual", g["_hook_before_install"](APP, "x") == ("x", ""))

# Every string the Updater shows is in all 8 languages
import re  # noqa: E402
code = open(os.path.join(UPDATER, "bua_updater_overlay.py"), encoding="utf-8").read()
keys = set(re.findall(r'\btr\(\s*"([a-z_]+)"', code))
missing = [f"{lang}:{key}" for lang in ("de", "en", "es", "fr", "it", "pl", "pt_BR", "ru") for key in sorted(
    keys - set(json.load(open(os.path.join(UPDATER, "translation", lang + ".json"), encoding="utf-8"))))]
check("every string is in all languages", keys and not missing, ", ".join(missing[:5]))

# The screen: scans on open, lists updates first, ticks
OTHER = "A Current Add-on"
setup(dict(old), installed=NOW - 3 * 86400)
g["APPS"][OTHER] = g["APPS"][APP]
updates[OTHER] = {"script": "x", "script_since": iso(NOW - 30 * 86400), "sources": {}}
g["is_installed"] = lambda name: name in (OTHER, APP)
g["scan_installed_addons_directory"] = lambda: {}
g["refresh_update_data"] = lambda timeout=15: None   # keep the made-up add-ons
screen = g["UpdaterScreen"]()
for _ in range(100):
    if not screen.loading:
        break
    time.sleep(0.1)
check("the screen scans the installed add-ons, updates first", not screen.loading and not screen.error
      and [(i[0], i[2]) for i in screen.items] == [(APP, True), (OTHER, False)], f"{screen.error} {screen.items}")
check("updates start ticked", screen.selected == {APP: True}, str(screen.selected))
try:
    screen._toggle_all()
    screen._toggle_all()
    screen.handle([])
    check("the screen handles input", screen.selected == {APP: True})
except Exception as exc:
    check("the screen handles input", False, repr(exc))

shutil.rmtree(work, ignore_errors=True)
finish()
