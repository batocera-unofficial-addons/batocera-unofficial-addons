"""The updates list builder (.github/updater/build_updates.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import build_updates as b  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        failures.append(name)


dirs = b.addon_dirs('''
APPNAME="MyApp"
INSTALL_DIR="/userdata/system/add-ons/${APPNAME,,}"
mkdir -p "$INSTALL_DIR/data"
# mkdir -p /userdata/system/add-ons/commented
wget -O /userdata/system/add-ons/thing.tar.gz https://example.invalid/x
mkdir -p /userdata/system/add-ons/bua
''')
check("addon_dirs: variables followed; comments, archives and shared folders left out", dirs == ["myapp"], str(dirs))

for line, want in (('[ -d /userdata/system/add-ons/x ] || exit 1', []),
                   ('if [ ! -d "/userdata/system/add-ons/x" ]; then', []),
                   ('if [[ -f /tmp/a && -d /userdata/system/add-ons/x ]]; then', []),
                   ('test -d /userdata/system/add-ons/x && echo old', []),
                   ('[ -d /userdata/system/add-ons/x ] || mkdir -p /userdata/system/add-ons/x', ["x"]),
                   ('unzip -q a.zip -d /userdata/system/add-ons/x', ["x"])):
    check(f"addon_dirs: {line}: {want}", b.addon_dirs(line) == want, str(b.addon_dirs(line)))

for line, good in (("none", True), ("github a/b", True), ("github a/b@tag/file*.zip", True),
                   ("folder a/b@main/some/path", True), ("folder a/b@main", False),
                   ("branch a/b", False), ("http://x", False)):
    check(f"source line {line!r}: {'known' if good else 'refused'}", bool(b.SOURCE.match(line)) == good)

check("pictures and text files aren't part of a fingerprint",
      b._skip("app/updater/README.md") and not b._skip("app/bua_installerx86.py"))

# since: kept while an id stays, and when fingerprints are made another way
app = b.load_json(b.CONFIG["lists"][0]["apps"])["apps"]
entry = next(e for e in app if b.installer_paths(e) and not b._skip(b.installer_paths(e)[0]))
count = {p.split("/", 1)[0]: 2 for p in b.installer_paths(entry)}
script = b.build_entry(entry, ["none"], {}, count, {}, True, "NOW")["script"]
for label, old, same, want in (
        ("same fingerprint", script, True, "OLD"), ("changed", "other", True, "NOW"),
        ("made another way", "other", False, "OLD")):
    got = b.build_entry(entry, ["none"], {}, count, {"script": old, "script_since": "OLD"}, same, "NOW")
    check(f"script_since, {label}: {want}", got["script_since"] == want, got["script_since"])


def fail(_value):
    raise OSError("no network")


b.LOOKUPS["github"] = lambda value: {"id": "new", "label": "v2", "date": "2026-01-02T03:04:05Z"}
found, failed = b.look_up(["github a/b"], {}, "NOW", False)
check("a source's first since is its own date", found["github a/b"]["since"] == "2026-01-02T03:04:05Z")
found, failed = b.look_up(["github a/b"], {"github a/b": {"id": "old", "since": "OLD"}}, "2026-03-01T00:00:00Z", False)
check("a new id: since now", found["github a/b"]["since"] == "2026-03-01T00:00:00Z")
for label, date, want in (
        ("published since the last run: its own date", "2026-01-02T01:00:00Z", "2026-01-02T01:00:00Z"),
        ("an old one made the latest: now", "2025-12-20T00:00:00Z", "2026-01-02T03:00:00Z"),
        ("a date in the future: now", "2026-01-09T00:00:00Z", "2026-01-02T03:00:00Z")):
    for kind in ("github", "branch"):
        b.LOOKUPS[kind] = lambda value: {"id": "new", "label": "v2", "date": date}
        spec = f"{kind} a/b"
        found, failed = b.look_up([spec], {spec: {"id": "old", "since": "OLD"}}, "2026-01-02T03:00:00Z", False)
        expected = want if kind == "github" else "2026-01-02T03:00:00Z"
        check(f"new id, {kind}, {label}", found[spec]["since"] == expected, found[spec]["since"])

# A GitHub release whose files are uploaded one by one is one update
RELEASE = {"id": 2, "tag_name": "v2", "published_at": "2026-01-02T01:00:00Z", "assets": []}


def asset(name, number, uploaded):
    return {"name": name, "id": number, "size": 1, "updated_at": f"2026-01-{uploaded}:00Z"}


def ids(spec, steps, first=None):
    """The ids a source has over runs: [(time, the release's files or None)]."""
    entry = {spec: first or {"id": "old", "label": "v1", "since": "OLD"}}
    seen = []
    for when, files in steps:
        if files is not None:
            RELEASE["assets"] = files
        entry, _failed = b.look_up([spec], entry, f"2026-01-{when}:00Z", False)
        seen.append(entry[spec]["id"])
    return seen


real_github, b.github = b.github, lambda path: [RELEASE] if "per_page" in path else RELEASE
b.LOOKUPS["github"] = b.lookup_github
LINUX, MAC = asset("app.AppImage", 1, "02T01:30"), asset("app.dmg", 2, "02T16:00")
steps = [("02T01:10", []), ("02T01:40", [LINUX]), ("02T03:00", None), ("02T17:00", [LINUX, MAC]), ("04T00:00", None)]
for spec in ("github a/b", "github a/b@newest"):
    got = ids(spec, steps)
    check(f"{spec}: nothing new while it's just published", got[:2] == ["old", "old"], str(got))
    check(f"{spec}: ... then new once, whatever is added", got[2] != "old" and len(set(got[2:])) == 1, str(got))
done = {"id": ids("github a/b", steps)[-1], "label": "v2", "since": "OLD"}
got = ids("github a/b", [("04T00:00", [asset("app.AppImage", 9, "03T00:00"), MAC])], done)
check("a file replaced: new", got[0] != done["id"])
got = ids("github a/b", [("09T00:00", [LINUX, MAC, asset("app.AppImage", 3, "08T00:00")])], done)
check("a file added days later (a rolling release): new", got[0] != done["id"])
got = ids("github a/b@nightly", [("02T03:00", [LINUX]), ("02T17:00", [LINUX, MAC])])
check("a tag's release: any added file is new", len(set(got)) == 2, str(got))
got = ids("github a/b", [("02T12:00", []), ("03T02:00", None)])
check("a release without files counts a day later", got[0] == "old" and got[1] != "old", str(got))
b.github = real_github

# Another app list's installer in the same folder
apps = lambda path: [{"name": "X", "install": f"curl -L https://github.com/{b.CONFIG['repo']}/raw/main/{path} | bash"}]
others = b.other_installers(apps("x/x.sh"), [apps("x/x.sh"), apps("x/x-arm64.sh")])
check("the other list's installers are known", others == {"x/x-arm64.sh"}, str(others))
real = b.tracked_files, b._skip, b.read
texts = {"x/x.sh": "echo x", "x/x-arm64.sh": "echo arm", "x/extra/run.sh": "echo run"}
b.tracked_files, b._skip, b.read = lambda folder: sorted(texts), lambda path: path not in texts, texts.get
check("its installer isn't part of the fingerprint", b.script_files("x/x.sh", True, others) == ["x/extra/run.sh", "x/x.sh"])
texts["x/x.sh"] = f"curl -L https://github.com/{b.CONFIG['repo']}/raw/main/x/x-arm64.sh | bash"
check("... unless this one runs it", "x/x-arm64.sh" in b.script_files("x/x.sh", True, others))
b.tracked_files, b._skip, b.read = real

safety = b.reinstall_safety.analyze
for script, verdict in (
        ('APP_DIR="/userdata/system/add-ons/x"\nrm -rf "${APP_DIR:?}/lib"', "keeps_settings"),
        ('APP_DIR="/userdata/system/add-ons/x"\nrm -rf "${APP_DIR:?}"', "may_reset"),
        ('T="/userdata/system/add-ons/.x-install"\nrm -rf "$T"', "keeps_settings"),
        ('rm -rf "/userdata/system/add-ons/x-install"', "may_reset")):
    check(f"{script.splitlines()[-1]}: {verdict}", safety(script)["verdict"] == verdict, str(safety(script)))

b.LOOKUPS["github"] = fail
old = {"id": "old", "label": "v1", "since": "OLD"}
found, failed = b.look_up(["github a/b"], {"github a/b": old}, "NOW", False)
check("a failed lookup keeps the last entry", found == {"github a/b": old} and failed == ["github a/b"])

print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
