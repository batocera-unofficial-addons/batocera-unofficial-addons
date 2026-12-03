#!/usr/bin/env python3
"""Point BUA at an updater package release: the release URL and SHA256 in
app/bua_installerx86.py (UPDATER_PACKAGE_URL / UPDATER_PACKAGE_SHA256) and
app/install_x86_new.sh (BUA_UPDATER_URL / BUA_UPDATER_SHA256).

usage: pin_release.py TAG SHA256 [REPO_ROOT]
Changes those four lines; exits 1 without writing if a file doesn't have
exactly one of each. If the package is switched off in
app/bua_installerx86.py (update_updater_package() / load_updater_package()
commented out with "# TEMP: updater overlay disabled"), it switches it
back on in the same change, so BUA never runs with the package on while
it still points at an older release."""
import re
import sys
from pathlib import Path

tag, sha = sys.argv[1], sys.argv[2].lower()
root = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).resolve().parent.parent
if not re.fullmatch(r"updater-v[0-9]+", tag):
    sys.exit(f"not an updater release tag: {tag}")
if not re.fullmatch(r"[0-9a-f]{64}", sha):
    sys.exit(f"not a SHA256: {sha}")

URL = re.compile(r"/releases/download/updater-v[0-9]+/bua-updater-x86_64\.tar\.gz")
PINS = {
    "app/bua_installerx86.py": re.compile(r'^(UPDATER_PACKAGE_SHA256 = ")[0-9a-f]{64}(")$', re.M),
    "app/install_x86_new.sh": re.compile(r'^(BUA_UPDATER_SHA256=")[0-9a-f]{64}(")$', re.M),
}

# The two lines that install and load the package, when commented out
SWITCHED_OFF = re.compile(
    r"^(\s*)# ((?:update|load)_updater_package\(\))  # TEMP: updater overlay disabled - uncomment to restore$",
    re.M)

updated = {}
switched_on = False
for name, sha_line in PINS.items():
    path = root / name
    text = path.read_text(encoding="utf-8")
    if len(URL.findall(text)) != 1 or len(sha_line.findall(text)) != 1:
        sys.exit(f"{name}: expected one release URL and one SHA256 pin; changed nothing")
    text = URL.sub(f"/releases/download/{tag}/bua-updater-x86_64.tar.gz", text)
    text = sha_line.sub(lambda m: m.group(1) + sha + m.group(2), text)
    if name == "app/bua_installerx86.py":
        found = SWITCHED_OFF.findall(text)
        if found and len(found) != 2:
            sys.exit(f"{name}: found {len(found)} of the 2 switched-off package lines; changed nothing")
        if found:
            text = SWITCHED_OFF.sub(lambda m: m.group(1) + m.group(2), text)
            switched_on = True
    updated[path] = text

for path, text in updated.items():
    path.write_text(text, encoding="utf-8")
print(f"Pinned {tag} ({sha}) in {', '.join(PINS)}")
if switched_on:
    print("Switched the updater package back on in app/bua_installerx86.py")
