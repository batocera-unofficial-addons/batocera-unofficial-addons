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
