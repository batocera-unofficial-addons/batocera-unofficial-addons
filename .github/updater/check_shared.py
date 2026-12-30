#!/usr/bin/env python3
"""Is this repo's Updater the same as the other app's?

BUA and SBUA run the same Updater. KevoBato/sbua is where it's changed;
BUA gets a copy. This compares the shared files with the other repo's main
branch and warns about differences. It never fails: while a change is on
its way from one repo to the other they differ.
"""
import json
import os
import subprocess
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
REPOS = ("KevoBato/sbua", "batocera-unofficial-addons/batocera-unofficial-addons")
# Each repo's own
OWN = ("app/updater/config.json", "app/updater/sources", ".github/updater/dev/",
       # BUA's old Updater, until it's removed
       "app/updater/converted/", "app/updater/catalog/", "app/updater/tools/",
       ".github/updater/build_update_catalog.py", ".github/updater/check_update_catalog.py",
       ".github/updater/no-update-tracking.txt")


def main():
    with open(os.path.join(ROOT, "app", "updater", "config.json"), encoding="utf-8") as fh:
        here = json.load(fh)["repo"]
    other = next(r for r in REPOS if r != here)
    files = subprocess.run(["git", "-C", ROOT, "ls-files", "app/updater", ".github/updater",
                            ".github/workflows/updater.yml"],
                           capture_output=True, text=True, check=True).stdout.split()
    differ = []
    for path in files:
        if path.startswith(OWN):
            continue
        try:
            with urllib.request.urlopen(f"https://raw.githubusercontent.com/{other}/main/{path}", timeout=20) as r:
                theirs = r.read()
        except Exception as exc:
            differ.append(f"{path} ({exc})")
            continue
        with open(os.path.join(ROOT, path), "rb") as fh:
            if fh.read().replace(b"\r\n", b"\n") != theirs.replace(b"\r\n", b"\n"):
                differ.append(path)
    for path in differ:
        print(f"::warning::{path} is not the same in {other}")
    print(f"{len(differ)} shared Updater file(s) differ from {other}")


if __name__ == "__main__":
    main()
