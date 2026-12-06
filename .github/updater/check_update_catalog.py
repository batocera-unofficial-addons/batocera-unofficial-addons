#!/usr/bin/env python3
"""Fail when an add-on in app/apps_x86.json ships without update tracking.

An add-on has update tracking when either
  - its installer reports what it installed (calls bua_register), or
  - the update catalog could read its installer and tell where the app
    comes from (a source family other than "unknown").

Add-ons that can't have either yet are listed, with a reason, in
no-update-tracking.txt next to this script. One of those that starts
passing gets a notice so it can come off the list.

usage: check_update_catalog.py CATALOG_JSON [REPO_ROOT]
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
catalog_path = Path(sys.argv[1])
root = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent.parent

# A real call, not a mention in a comment.
CALL = re.compile(r"^[^#\n]*\bbua_register\b", re.M)


def exceptions():
    found = {}
    for line in (HERE / "no-update-tracking.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, reason = line.partition("|")
        found[name.strip()] = reason.strip()
    return found


def registers_itself(entry):
    path = str(entry.get("installer_path") or "")
    if not path:
        return False
    file = (root / path).resolve()
    if root.resolve() not in file.parents or not file.is_file():
        return False
    return bool(CALL.search(file.read_text(encoding="utf-8", errors="replace")))


def main():
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    apps = json.loads((root / "app" / "apps_x86.json").read_text(encoding="utf-8"))["apps"]
    entries = {e.get("app"): e for e in catalog.get("apps", [])}
    allowed = exceptions()

    missing, now_tracked, tracked_count = [], [], 0
    for app in apps:
        name = app.get("name")
        entry = entries.get(name)
        if entry is None:
            tracked, why = False, "no update catalog entry"
        elif registers_itself(entry):
            tracked, why = True, ""
        elif entry.get("fetch_status") != "ok":
            tracked, why = False, f"installer could not be read ({entry.get('fetch_error') or entry.get('fetch_status')})"
        elif entry.get("source_family") in (None, "unknown"):
            tracked, why = False, "can't tell where the app is downloaded from"
        else:
            tracked, why = True, ""

        if tracked:
            tracked_count += 1
            if name in allowed:
                now_tracked.append(name)
        elif name not in allowed:
            missing.append((name, why))

    names = {a.get("name") for a in apps}
    for name in now_tracked:
        print(f"::notice::{name} now has update tracking; remove it from .github/update-catalog/no-update-tracking.txt")
    for name in sorted(set(allowed) - names):
        print(f"::notice::{name} is in no-update-tracking.txt but not in app/apps_x86.json; remove it")

    if missing:
        for name, why in missing:
            print(f"::error::{name}: no update tracking ({why})")
        print(
            "\nEach add-on needs update tracking so BUA's Updater can tell users when it has a new version.\n"
            "Either have the installer report what it installed, right after a successful download:\n\n"
            '    if declare -F bua_register >/dev/null 2>&1; then\n'
            '        bua_register "$VERSION" "github_release" "<owner>" "<repo>" "custom" "" "" "" "$VERSION"\n'
            "    fi\n\n"
            "or, if that isn't possible, add it to .github/update-catalog/no-update-tracking.txt with the reason."
        )
        return 1

    print(f"Update tracking: {tracked_count} of {len(apps)} add-ons tracked, "
          f"{len(apps) - tracked_count} listed as exceptions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
