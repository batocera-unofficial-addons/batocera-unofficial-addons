#!/usr/bin/env python3
"""Write app/latest-versions.json: the latest GitHub release of every
upstream project an add-on installer downloads from.

Run on a schedule by .github/workflows/latest-versions.yml with the
workflow's token, so boxes can read this one file from main instead of
asking the GitHub API themselves (60 requests an hour without a token).

For each add-on in app/apps_x86.json and app/apps_arm64.json, the
installer in this repo is scanned for GitHub release links
(api.github.com/repos/OWNER/REPO/releases..., github.com/OWNER/REPO/
releases/...). A link to the latest release follows the repo's latest
release; a link pinned to one tag (/releases/download/TAG/) follows that
release, whose assets change when it is re-uploaded. Simple shell variables (REPO="owner/name", ${REPO}) are
filled in from the script's own assignments.

The file only changes when a release does: there is no timestamp in it,
so an hour with no new releases makes no commit. When a lookup fails, the
repo's entry from the last run is kept and the failure is printed, so one
GitHub hiccup doesn't drop add-ons from the file. The same goes for a
release found missing or with no files: BUA updates a release by deleting
it and uploading again under the same tag, and a run can land in between.
A replaced release shows up as a new "id" and newer upload times.

Usage: update_latest_versions.py [--dry-run]
  --dry-run  list which repos each add-on maps to, without calling GitHub
Needs GITHUB_TOKEN (or GH_TOKEN) in the environment unless --dry-run.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Set

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
APP_LISTS = ["app/apps_x86.json", "app/apps_arm64.json"]
OUTPUT = "app/latest-versions.json"
SCHEMA = 1

# An installer in this repo, as the app lists link to it
INSTALLER_RE = re.compile(
    r"batocera-unofficial-addons/batocera-unofficial-addons/"
    r"(?:raw/refs/heads/main|raw/main|refs/heads/main|main)/(\S+?\.sh)\b")
# A GitHub release link: API or web, download or listing, and what follows
# (/download/TAG/..., /tags/TAG, /latest...)
RELEASE_RE = re.compile(
    r"(?:api\.github\.com/repos|github\.com)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/releases"
    r"(?:/(download|tags)/([^/\s\"'$]+))?")
# Shell assignments: NAME="value" / NAME=value
ASSIGN_RE = re.compile(r'^\s*(?:export\s+|local\s+)?([A-Za-z_]\w*)=["\']?([^"\'\s;]+)["\']?', re.M)
VAR_RE = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def installer_paths(entry: dict) -> List[str]:
    return INSTALLER_RE.findall(entry.get("install", ""))


def expand(text: str, shell_vars: Dict[str, str]) -> str:
    # Twice, for a variable built from another (REPO="$OWNER/$NAME")
    for _ in range(2):
        text = VAR_RE.sub(lambda m: shell_vars.get(m.group(1) or m.group(2), m.group(0)), text)
    return text


def repos_in_script(path: str) -> Set[str]:
    """What the script downloads releases from: "owner/repo" for the latest
    release (a /latest link or the release listing), or "owner/repo@TAG"
    for a link pinned to one tag (BUA's own repo keeps each add-on's files
    in a release of their own, so its "latest" says nothing about them)."""
    full = os.path.join(ROOT, path)
    if not os.path.isfile(full):
        return set()
    with open(full, encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    shell_vars = dict(ASSIGN_RE.findall(src))
    repos = set()
    for owner, name, kind, tag in RELEASE_RE.findall(expand(src, shell_vars)):
        name = re.sub(r"\.git$", "", name)
        if "$" in owner or "$" in name:
            continue
        if kind and tag and re.search(r"[][*?{}()|\\]", tag):
            continue  # a pattern the script matches tags against, not a tag
        if kind and tag and tag != "latest":
            repos.add(f"{owner}/{name}@{urllib.parse.unquote(tag)}")
        else:
            repos.add(f"{owner}/{name}")
    return repos


def app_repos() -> Dict[str, List[str]]:
    """Add-on name -> GitHub repos its installer downloads releases from."""
    result: Dict[str, Set[str]] = {}
    for listing in APP_LISTS:
        with open(os.path.join(ROOT, listing), encoding="utf-8") as fh:
            apps = json.load(fh)["apps"]
        for entry in apps:
            for path in installer_paths(entry):
                found = repos_in_script(path)
                if found:
                    result.setdefault(entry["name"], set()).update(found)
    return {k: sorted(v) for k, v in sorted(result.items())}


def github_get(url: str, token: str):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "bua-latest-versions",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def release_info(rel: dict, per_asset: bool) -> dict:
    """A release, kept short since every box downloads this file. Rolling
    releases ("continuous", "nightly") keep their tag, so the newest asset
    upload time shows a new build. A pinned tag also lists each asset's
    upload time: BUA's AppImages release holds many add-ons' files, and
    only the add-on's own file says whether it changed."""
    assets = rel.get("assets", [])
    info = {
        # A new id each time a release is deleted and made again under the
        # same tag, which is how BUA's own releases are updated
        "id": rel.get("id"),
        "tag": rel.get("tag_name"),
        "published_at": rel.get("published_at"),
        "prerelease": bool(rel.get("prerelease")),
        "assets_updated_at": max((a.get("updated_at") or "" for a in assets), default=None),
    }
    if per_asset:
        info["assets"] = {a["name"]: a.get("updated_at") for a in assets}
    return info


def latest_release(repo: str, token: str) -> Optional[dict]:
    """For "owner/repo@TAG", that tag's release. Otherwise the latest
    release, or the newest pre-release when a repo has only those. None
    when there is no such release (a repo's plain tags aren't followed)."""
    repo, _, tag = repo.partition("@")
    base = f"https://api.github.com/repos/{repo}"
    if tag:
        try:
            return release_info(github_get(f"{base}/releases/tags/{urllib.parse.quote(tag)}", token), True)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise
    try:
        return release_info(github_get(f"{base}/releases/latest", token), False)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    releases = github_get(f"{base}/releases?per_page=1", token)
    return release_info(releases[0], False) if releases else None


def main() -> int:
    dry_run = "--dry-run" in sys.argv[1:]
    mapping = app_repos()
    repos = sorted({r for rs in mapping.values() for r in rs})
    print(f"{len(mapping)} add-ons download from {len(repos)} GitHub repos")
    if dry_run:
        for app, rs in mapping.items():
            print(f"  {app}: {', '.join(rs)}")
        return 0

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("GITHUB_TOKEN is not set", file=sys.stderr)
        return 1

    out_path = os.path.join(ROOT, OUTPUT)
    previous = {}
    if os.path.isfile(out_path):
        with open(out_path, encoding="utf-8") as fh:
            previous = json.load(fh).get("repos", {})

    releases, failed = {}, []
    for repo in repos:
        try:
            info = latest_release(repo, token)
        except Exception as e:
            failed.append(repo)
            print(f"::warning::{repo}: lookup failed ({e}); keeping last run's entry")
            if repo in previous:
                releases[repo] = previous[repo]
            continue
        # A release replaced under the same tag is deleted, made again, then
        # has its files uploaded. A run in between finds the tag missing or
        # the release empty; keep last run's entry rather than publish that
        emptied = (info is not None and not info.get("assets_updated_at")
                   and previous.get(repo, {}).get("assets_updated_at"))
        if info is None or emptied:
            state = "no release" if info is None else "release has no files"
            if repo in previous:
                print(f"::warning::{repo}: {state} (mid-replacement?); keeping last run's entry")
                releases[repo] = previous[repo]
            else:
                print(f"{repo}: {state}")
            continue
        releases[repo] = info

    if failed and len(failed) == len(repos):
        print("Every lookup failed; leaving the file as it is", file=sys.stderr)
        return 1

    data = {
        "schema": SCHEMA,
        "apps": {app: rs for app, rs in mapping.items() if any(r in releases for r in rs)},
        "repos": releases,
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"Wrote {OUTPUT}: {len(releases)} repos, {len(data['apps'])} add-ons, {len(failed)} lookups failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
