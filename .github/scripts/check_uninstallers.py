#!/usr/bin/env python3
"""Check the add-on uninstallers that app/apps_x86.json and app/apps_arm64.json
point at.

Fails the check (these uninstallers can't work):
  - an uninstaller in this repo that bash can't parse
  - an uninstaller on another site that is gone (HTTP 404 or 410)

Warns (worth a look, but a pattern match, not proof):
  - the installer adds a custom.sh boot line and the uninstaller never
    touches custom.sh
  - the installer adds a gamelist entry and the uninstaller never removes
    one (nor the folder the gamelist is in)
  - the installer creates a service the uninstaller doesn't remove

check_apps_json.py checks that every uninstaller exists; this checks what is
in them.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_LISTS = ["app/apps_x86.json", "app/apps_arm64.json"]

# A script in this repo, in any of the URL forms the app lists use
REPO_SCRIPT = re.compile(
    r"batocera-unofficial-addons/batocera-unofficial-addons/"
    r"(?:raw/refs/heads/main|raw/main|main)/(\S+?\.sh)(?=\s|$)"
)
URL = re.compile(r"https?://\S+")

# What counts as an uninstaller handling each thing. The bua_* names are the
# shared helpers in app/bua_uninstall_helpers.sh.
HANDLES_BOOT_LINE = re.compile(r"custom\.sh|bua_remove_boot_line")
HANDLES_GAMELIST = re.compile(
    r"gamelist|bua_remove_game|bua_remove_flatpak|/removegames/"
    # or removes the whole system folder the gamelist is in
    r"|rm\s+-[a-z]*r[a-z]*\s+\"?(?:/userdata/roms/[A-Za-z0-9_-]+|\$\{?ROMS?_DIR)"
)
HANDLES_SERVICE = re.compile(r"/userdata/system/services|batocera-services|bua_remove_service")

ADDS_BOOT_LINE = re.compile(r">>\s*\"?(?:/userdata/system/custom\.sh|\$\{?(?:csh|CUSTOM\w*|custom\w*)\}?)\"?")
ADDS_GAMELIST_ENTRY = re.compile(r"gamelist[\s\S]*(?:xmlstarlet|<game>)|(?:xmlstarlet|<game>)[\s\S]*gamelist")
ADDS_SERVICE = re.compile(r"/userdata/system/services/([A-Za-z0-9_.-]+)")

# Set up by an installer for other add-ons too, so its uninstaller rightly
# leaves them: BUA's own symlink_manager service, and Docker (the Docker
# add-on's batocera-containers boot line and service)
SHARED = re.compile(r"symlink_manager|batocera-containers|/services/docker\b")


def repo_script(command: str):
    match = REPO_SCRIPT.search(command or "")
    return match.group(1) if match else None


def code(path: Path) -> str:
    """The script without its comment lines."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))


def syntax_error(path: Path):
    result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    if result.returncode == 0:
        return None
    return " / ".join(result.stderr.strip().replace(str(path) + ": ", "").splitlines())


def url_status(url: str):
    """The HTTP status of url, or None if it couldn't be reached at all."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "bua-ci"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def leftovers(install: str, uninstall: str):
    """What the installer adds that the uninstaller looks like it leaves."""
    found = []
    # A boot line is shared if it, or one of the lines just above it (where
    # the script it runs is usually named), mentions shared setup
    lines = install.splitlines()
    own_boot_lines = [
        i for i, line in enumerate(lines)
        if ADDS_BOOT_LINE.search(line) and not SHARED.search("\n".join(lines[max(0, i - 6):i + 1]))
    ]
    if own_boot_lines and not HANDLES_BOOT_LINE.search(uninstall):
        found.append("the installer adds a custom.sh boot line; the uninstaller never touches custom.sh")
    if ADDS_GAMELIST_ENTRY.search(install) and not HANDLES_GAMELIST.search(uninstall):
        found.append("the installer adds a gamelist entry; the uninstaller never removes one")
    services = {s for s in ADDS_SERVICE.findall(install)
                if not s.startswith("$") and not SHARED.search("/services/" + s)}
    missing = sorted(s for s in services if s not in uninstall)
    if missing and not HANDLES_SERVICE.search(uninstall):
        found.append("the installer creates service " + ", ".join(missing) + "; the uninstaller doesn't remove it")
    return found


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    checked_scripts: set[str] = set()
    checked_urls: dict[str, object] = {}

    for rel in APP_LISTS:
        apps = json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))["apps"]
        for app in apps:
            name = app.get("name", "?")
            where = f'{rel}: "{name}"'
            uninstall_cmd = app.get("uninstall") or ""
            script = repo_script(uninstall_cmd)

            if script:
                path = REPO_ROOT / script
                if not path.is_file():
                    continue  # check_apps_json.py reports missing scripts
                if script not in checked_scripts:
                    checked_scripts.add(script)
                    problem = syntax_error(path)
                    if problem:
                        errors.append(f"{where}: {script} can't run: {problem}")
                install = repo_script(app.get("install") or "")
                if install and (REPO_ROOT / install).is_file():
                    for found in leftovers(code(REPO_ROOT / install), code(path)):
                        warnings.append(f"{where}: {script}: {found}")
            else:
                for url in URL.findall(uninstall_cmd):
                    if url not in checked_urls:
                        checked_urls[url] = url_status(url)
                    status = checked_urls[url]
                    if status in (404, 410):
                        errors.append(f"{where}: its uninstaller {url} is gone (HTTP {status})")
                    elif status is None or status >= 400:
                        warnings.append(f"{where}: couldn't check its uninstaller {url} ({status or 'no answer'})")

    for w in warnings:
        print(f"::warning::{w}")
    for e in errors:
        print(f"::error::{e}")
    print(f"Checked {len(checked_scripts)} uninstallers in the repo and {len(checked_urls)} elsewhere: "
          f"{len(errors)} problem(s), {len(warnings)} warning(s).")

    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        lines = ["## Uninstaller check", ""]
        if errors:
            lines += [f"### ❌ {len(errors)} uninstaller(s) can't work", ""] + [f"- {e}" for e in errors] + [""]
        else:
            lines += ["### ✅ Every uninstaller can run", ""]
        if warnings:
            lines += [f"<details><summary>{len(warnings)} possible leftover(s)</summary>", ""]
            lines += [f"- {w}" for w in warnings] + ["", "</details>"]
        with open(summary_file, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
