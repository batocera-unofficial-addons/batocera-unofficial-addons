#!/usr/bin/env python3
"""Write the updates lists: what the Updater compares installs against.

app/updater/config.json names the app lists, each with its sources and the
updates list to write (app/updates.json for x86). For every add-on in an app
list it records:

  script         a fingerprint of the add-on's installer and the repo
                 files it uses: the whole add-on folder when no other
                 add-on installs from it, else the installer alone, plus
                 any repo file it links to (uninstallers, pictures and
                 text files left out: they change no install)
  script_since   when this run first saw that fingerprint
  keeps_settings False when running the installer again may delete the
                 add-on's settings (reinstall_safety.py)
  sources        for each upstream source in app/updater/sources.json,
                 an "id" that changes whenever the source has something
                 new, a "label" to show (a tag) and "since", when this
                 file first had that id
  flatpaks       Flatpak app ids, which boxes check themselves
  addon_dirs     the folders in /userdata/system/add-ons its installer fills:
                 an install that leaves all of them empty went wrong
  folder         the add-on's own folder in the repo, which is also its
                 folder in /userdata/system/add-ons: boxes count the add-on
                 as installed when that folder has files

A box records "script" and every source "id" when an add-on installs, and
offers an update when any of them differs on a later scan, unless the add-on
was installed after "since" (then the install already had it: it ran in the
minutes before this file caught up, or before the box recorded anything).
"since" only moves when an id does, so a run that finds nothing new
changes nothing.

When a lookup fails, the source's entry from the last run is kept, so one
network hiccup doesn't make every box see a change. A GitHub release that
is missing or has no files (BUA replaces releases by deleting them and
uploading again under the same tag) is treated the same way. So is one that
is still being uploaded, and files added to it later don't count as new: a
release is one update, not one for each file.

Usage: build_updates.py [--check] [--offline]
  --check    only check the source lists against the app lists
  --offline  no lookups: sources keep last run's entries (tests)
Lookups use GITHUB_TOKEN (or GH_TOKEN) when it is set.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("BUA_REPO") or os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import reinstall_safety  # noqa: E402

with open(os.path.join(ROOT, "app", "updater", "config.json"), encoding="utf-8") as _fh:
    CONFIG = json.load(_fh)
# Tests: a folder for the updates lists, instead of the checkout
OUT_DIR = os.environ.get("BUA_UPDATES_DIR") or ROOT
SCHEMA = 2
# How "script" is made. When that changes every fingerprint does, though no
# add-on did: raise this, and the "since" dates are kept for that one run.
FINGERPRINT = 3
URL_HASH_LIMIT = 8 * 1024 * 1024
# Installers are fetched with curl, and some sites (npsget, iso2zar) send
# curl the script but anything else a web page that changes on every visit.
USER_AGENT = "curl/8.5.0"

# A file of this repo, as installers and the app list link to it
REPO_FILE = re.compile(
    re.escape(CONFIG["repo"]) + r"/(?:raw/)?(?:refs/heads/)?main/([A-Za-z0-9_.+/-]+?\.[A-Za-z0-9]+)(?=[\s\"'|;)>]|$)")
SOURCE = re.compile(
    r"^(?:none"
    r"|github [\w.-]+/[\w.-]+(?:@[^\s/]+(?:/\S+)?)?"
    r"|branch [\w.-]+/[\w.-]+@\S+"
    r"|folder [\w.-]+/[\w.-]+@[^\s/]+/\S+"
    r"|forgejo [\w.-]+/[\w.-]+/[\w.-]+(?:@[^\s/]+)?"
    r"|flatpak [\w.-]+"
    r"|url https?://\S+)$")


def read(path: str) -> str:
    with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace") as fh:
        return fh.read()


def load_json(path: str):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- checks

def check_sources(apps: list, sources: dict, app_list: str, source_list: str) -> list:
    """Problems with sources.json: add-ons missing, unknown, or a source
    line that isn't one of the known types."""
    names = {a["name"] for a in apps}
    problems = [f"{n}: no entry in {source_list}" for n in sorted(names - set(sources))]
    problems += [f"{n}: in {source_list} but not in {app_list}" for n in sorted(set(sources) - names)]
    for name, lines in sources.items():
        if not isinstance(lines, list) or not lines:
            problems.append(f"{name}: needs a list of sources (or [\"none\"])")
            continue
        for line in lines:
            if not isinstance(line, str) or not SOURCE.match(line):
                problems.append(f"{name}: unknown source {line!r}")
    return problems


# ---------------------------------------------------------------- scripts

def installer_paths(entry: dict) -> list:
    return [p for p in REPO_FILE.findall(entry.get("install", "")) if p.endswith(".sh")]


def _skip(path: str) -> bool:
    return (path.endswith(("_uninstall.sh", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".md")) or "/__pycache__/" in path
            or (path.startswith("app/") and path.endswith(".json"))
            or not os.path.isfile(os.path.join(ROOT, path)))


def tracked_files(folder: str) -> list:
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--", folder],
                         capture_output=True, text=True, check=True).stdout
    return [p for p in out.split("\0") if p]


def script_files(installer: str, own_folder: bool, others: frozenset = frozenset()) -> list:
    """The repo files an installer uses: its folder when the add-on has it
    to itself, the installer, and repo files it links to (followed into
    the scripts they are). Not others, the installers of the other app
    lists (ARM64's beside x86's), unless it links to them."""
    files, todo = set(), [installer]
    if own_folder:
        # Files in git only: a local __pycache__ or editor file is no change
        folder = installer.split("/", 1)[0]
        for rel in tracked_files(folder):
            if not _skip(rel) and rel not in others:
                files.add(rel)
                if rel.endswith(".sh"):
                    todo.append(rel)
    seen = set()
    while todo:
        path = todo.pop()
        if path in seen or _skip(path):
            continue
        seen.add(path)
        files.add(path)
        if path.endswith((".sh", ".py")):
            todo += REPO_FILE.findall(read(path))
    return sorted(files)


def fingerprint(files: list) -> str:
    digest = hashlib.sha256()
    for path in files:
        with open(os.path.join(ROOT, path), "rb") as fh:
            data = fh.read().replace(b"\r\n", b"\n")
        digest.update(path.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()[:16]


def last_change(files: list) -> str:
    """When main last changed these files (for a first run only: after that
    "since" is when a run first saw a fingerprint). First-parent, so a
    merged pull request counts from its merge, not its older commits."""
    try:
        out = subprocess.run(["git", "-C", ROOT, "log", "-1", "--first-parent", "--format=%cI", "--", *files],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        return utc(out)
    except Exception:
        return ""


def utc(stamp: str) -> str:
    """An ISO time as YYYY-MM-DDTHH:MM:SSZ, "" when it isn't one."""
    from datetime import datetime, timezone
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return ""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hours_between(earlier: str, later: str) -> float:
    """Hours from one UTC time to another; endless when it's negative."""
    from datetime import datetime
    form = "%Y-%m-%dT%H:%M:%SZ"
    try:
        hours = (datetime.strptime(later, form) - datetime.strptime(earlier, form)).total_seconds() / 3600
    except ValueError:
        return float("inf")
    return hours if hours >= 0 else float("inf")


def keeps_settings(installer: str) -> bool:
    """For the installer and any of this repo's installers it runs."""
    todo, seen = [installer], set()
    while todo:
        path = todo.pop()
        if path in seen or _skip(path):
            continue
        seen.add(path)
        try:
            result = reinstall_safety.analyze(read(path))
        except Exception:
            return False
        if result.get("verdict") != "keeps_settings":
            return False
        for url in result.get("nested") or []:
            todo += REPO_FILE.findall(url)
    return True


# A line that creates or writes into a folder of /userdata/system/add-ons
ADDON_WRITE = re.compile(
    r"(?:mkdir\s+(?:-p\s+)?|-o\s+|-O\s+|--output\s+|-d\s+|-C\s+|>\s*"
    r"|mv\s+(?:-f\s+)?\S+\s+|cp\s+(?:-[a-zA-Z]+\s+)?\S+\s+)"
    r"[\"']?/userdata/system/add-ons/([A-Za-z0-9][A-Za-z0-9._+-]*)")
# "[ -d folder ]" only looks whether it's there
CONDITION = re.compile(r"(?:^|(?<=[\s;&|(!]))(?:\[\[?\s.*?\s\]\]?(?=[\s;&|)]|$)|test\s[^;&|]*)")
ASSIGNMENT = re.compile(r"""(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(["']?)([^"'\n;]*?)\2\s*$""")
# Folders of add-ons/ that aren't one add-on's own
SHARED_DIRS = {"bua", "bua_logos", "sbua", "sbua_logos", "tmp", "bin", "lib", "logs", "extra"}
# An archive put there to unpack is deleted again: nothing to look for later
ARCHIVE = re.compile(r"\.(?:tar|tgz|gz|xz|zst|bz2|zip|7z|part)$")


def addon_dirs(script: str) -> list:
    """The folders in /userdata/system/add-ons an installer fills."""
    variables = {}
    for name, _quote, value in ASSIGNMENT.findall(script):
        variables.setdefault(name, value)

    def expand(text: str) -> str:
        for _ in range(8):
            before = text
            for name, value in variables.items():
                text = text.replace("${" + name + ",,}", value.lower()).replace("${" + name + "}", value)
                text = re.sub(rf"\${name}\b", lambda _m, v=value: v, text)
            if text == before:
                break
        return text

    found = set()
    for line in script.splitlines():
        if not line.lstrip().startswith("#"):
            found.update(ADDON_WRITE.findall(expand(CONDITION.sub(" ", line))))
    return sorted(name for name in found - SHARED_DIRS if not ARCHIVE.search(name))


# ---------------------------------------------------------------- lookups

def http(url: str, method: str = "GET", headers: dict | None = None, limit: int | None = None):
    """(status, headers, body) of a request; body None for HEAD."""
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = None if method == "HEAD" else resp.read(limit + 1 if limit else -1)
        return resp.status, resp.headers, body


def github(path: str):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return json.loads(http("https://api.github.com/" + path, headers=headers)[2])


def short_hash(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def files_end(files: list) -> str:
    """When the last of a release's files was uploaded."""
    return max((f[3] or "" for f in files), default="")


def lookup_github(spec: str) -> dict | None:
    """spec: OWNER/REPO, OWNER/REPO@newest, OWNER/REPO@TAG or
    OWNER/REPO@TAG/FILE-GLOB. None when there is no release (or no file)."""
    repo, _, rest = spec.partition("@")
    tag, _, pattern = rest.partition("/")
    base = f"repos/{repo}"
    try:
        if tag and tag != "newest":
            release = github(f"{base}/releases/tags/{urllib.parse.quote(tag)}")
        elif tag == "newest":
            releases = github(f"{base}/releases?per_page=1")
            release = releases[0] if releases else None
        else:
            try:
                release = github(f"{base}/releases/latest")
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
                releases = github(f"{base}/releases?per_page=1")  # only pre-releases
                release = releases[0] if releases else None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if not release:
        return None
    assets = [a for a in release.get("assets") or []
              if not pattern or fnmatch.fnmatch(a.get("name", ""), pattern)]
    if pattern and not assets:
        return None  # emptied mid-replacement, or the file is gone
    files = sorted((a.get("name"), a.get("id"), a.get("size"), a.get("updated_at")) for a in assets)
    published = release.get("published_at") or ""

    def release_id(files: list) -> str:
        return short_hash([release.get("id"), release.get("tag_name"), files])

    # The ids it had while its files were being uploaded. Not for one that
    # gets files long after it was published: a rolling release.
    earlier = [] if tag and tag != "newest" else [
        release_id([f for f in files if (f[3] or "") <= upto]) for upto in sorted({f[3] or "" for f in files})
        if hours_between(utc(published), utc(files_end(files))) <= UPLOAD_HOURS]
    date = max((a.get("updated_at") or "" for a in assets), default="") or release.get("published_at") or ""
    # One file of a release that holds many (BUA's AppImages): its date
    label = date[:10] if pattern else release.get("tag_name") or ""
    # A draft's files can be older than the release itself
    return {"id": release_id(files), "label": label, "date": max(date, published),
            "earlier": earlier, "files": len(files), "published": "" if pattern else published}


def lookup_branch(spec: str) -> dict | None:
    repo, _, branch = spec.partition("@")
    commit = github(f"repos/{repo}/commits/{urllib.parse.quote(branch)}")
    sha = commit.get("sha") or ""
    if not sha:
        return None
    date = ((commit.get("commit") or {}).get("committer") or {}).get("date") or ""
    return {"id": sha[:16], "label": sha[:7], "date": date}


def lookup_folder(spec: str) -> dict | None:
    """spec: OWNER/REPO@BRANCH/PATH, for an installer that runs another
    repo's code: the latest commit that touched PATH."""
    repo, _, rest = spec.partition("@")
    branch, _, path = rest.partition("/")
    commits = github(f"repos/{repo}/commits?per_page=1&sha={urllib.parse.quote(branch)}"
                     f"&path={urllib.parse.quote(path)}")
    if not commits:
        return None
    date = ((commits[0].get("commit") or {}).get("committer") or {}).get("date") or ""
    return {"id": commits[0]["sha"][:16], "label": commits[0]["sha"][:7], "date": date}


def lookup_forgejo(spec: str) -> dict | None:
    """spec: HOST/OWNER/REPO, or HOST/OWNER/REPO@TAG for that tag's release."""
    host, _, repo = spec.partition("/")
    repo, _, tag = repo.partition("@")
    which = f"tags/{urllib.parse.quote(tag)}" if tag else "latest"
    release = json.loads(http(f"https://{host}/api/v1/repos/{repo}/releases/{which}",
                              headers={"Accept": "application/json"})[2])
    if not release.get("tag_name"):
        return None
    files = sorted((a.get("name"), a.get("id"), a.get("size")) for a in release.get("assets") or [])
    return {"id": short_hash([release.get("id"), release.get("tag_name"), files]),
            "label": release.get("tag_name"), "date": release.get("published_at") or ""}


def lookup_url(url: str) -> dict | None:
    """Small files by their content; big ones by their headers."""
    import email.utils
    try:
        _status, headers, _ = http(url, "HEAD")
    except urllib.error.HTTPError as exc:
        if exc.code not in (403, 405):
            raise
        headers = {}
    length = headers.get("Content-Length")
    modified = headers.get("Last-Modified") or ""
    date = ""
    if modified:
        try:
            date = email.utils.parsedate_to_datetime(modified).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            pass
    if not length or int(length) <= URL_HASH_LIMIT:
        body = http(url, limit=URL_HASH_LIMIT)[2]
        if len(body) <= URL_HASH_LIMIT:
            return {"id": hashlib.sha256(body).hexdigest()[:16], "label": "", "date": date}
    marker = headers.get("ETag") or modified or length
    if not marker:
        return None
    return {"id": short_hash([marker, length]), "label": "", "date": date}


LOOKUPS = {"github": lookup_github, "branch": lookup_branch, "folder": lookup_folder,
           "forgejo": lookup_forgejo, "url": lookup_url}


# Sources whose date is when their files were published. A commit's isn't:
# it can be pushed long after it was made.
RELEASES = ("github", "forgejo")
RECENT_HOURS = 12
# A release's files can be uploaded one by one, for hours (Brave's: 15). It
# counts once it has been out this long,
SETTLE_HOURS = 1
# ... one without files a day later (some never have any: Telegraf),
EMPTY_HOURS = 24
# ... and files added within this long of publishing it are still the same one.
UPLOAD_HOURS = 72


def still_uploading(info: dict, now: str) -> bool:
    age = hours_between(utc(info.get("published") or ""), now)
    return age < (SETTLE_HOURS if info.get("files") else EMPTY_HOURS)


# ---------------------------------------------------------------- main

def look_up(wanted: list, previous: dict, now: str, offline: bool) -> tuple:
    """({source: entry}, [sources whose lookup failed])."""
    found, failed = {}, []
    for spec in wanted:
        if offline:
            if spec in previous:
                found[spec] = previous[spec]
            continue
        kind, value = spec.split(" ", 1)
        info, why = None, "nothing found (mid-replacement?)"
        try:
            info = LOOKUPS[kind](value)
        except Exception as exc:
            why = f"lookup failed ({exc})"
            failed.append(spec)
        old = previous.get(spec)
        if info and old and old.get("id") != info["id"]:
            if old.get("id") in info.get("earlier", ()):
                info["id"] = old["id"]   # the same release, with more files
            elif still_uploading(info, now):
                info, why = None, "just published, may still be uploading"
        if info is None:
            print(f"::warning::{spec}: {why}" + ("; keeping last run's entry" if old else ""))
            if old:
                found[spec] = old
            continue
        # "since": kept while the id stays. For a new id, when it appeared:
        # its own date the first time a source is seen, or for a release
        # published since about the last run. GitHub starts these runs hours
        # late, and boxes that installed in between already have it. Anything
        # older only counts from now (a test release made the latest one).
        since = utc(info.get("date", "")) or now
        if old and old.get("id") == info["id"]:
            since = old.get("since") or now
        elif old and not (kind in RELEASES and hours_between(since, now) <= RECENT_HOURS):
            since = now
        found[spec] = {"id": info["id"], "label": info["label"], "since": since}
    return found, failed


def other_installers(apps: list, all_apps: list) -> frozenset:
    """The installers only the other app lists use."""
    def paths(entries):
        return {p for entry in entries for p in installer_paths(entry)}
    return frozenset(set().union(*(paths(a) for a in all_apps)) - paths(apps))


def build_entry(entry: dict, lines: list, found: dict, folder_count: dict, old: dict,
                same_fingerprint: bool, now: str, others: frozenset = frozenset()) -> dict:
    """One add-on's entry in the updates list."""
    record = {"keeps_settings": True}
    installers = installer_paths(entry)
    own = [p.split("/", 1)[0] for p in installers if folder_count[p.split("/", 1)[0]] == 1]
    if own:
        record["folder"] = own[0]
    files = sorted({f for path in installers
                    for f in script_files(path, folder_count[path.split("/", 1)[0]] == 1, others)})
    if files:
        record["script"] = fingerprint(files)
        if old.get("script") and (old["script"] == record["script"] or not same_fingerprint):
            record["script_since"] = old.get("script_since") or now
        else:
            record["script_since"] = now if old.get("script") else (last_change(files) or now)
        present = [p for p in installers if not _skip(p)]
        record["keeps_settings"] = all(keeps_settings(p) for p in present)
        dirs = sorted({d for p in present for d in addon_dirs(read(p))})
        if dirs:
            record["addon_dirs"] = dirs
    record["sources"] = {s: found[s] for s in lines if s in found}
    flatpaks = [s.split(" ", 1)[1] for s in lines if s.startswith("flatpak ")]
    if flatpaks:
        record["flatpaks"] = flatpaks
    return record


def main() -> int:
    args = sys.argv[1:]
    lists, problems = [], []
    for item in CONFIG["lists"]:
        apps, sources = load_json(item["apps"])["apps"], load_json(item["sources"])["apps"]
        problems += check_sources(apps, sources, item["apps"], item["sources"])
        lists.append((item, apps, sources))
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        print("Every add-on needs its sources, or [\"none\"].", file=sys.stderr)
        return 1
    if "--check" in args:
        for item, apps, _sources in lists:
            print(f"{item['sources']} covers all {len(apps)} add-ons")
        return 0

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    previous, last_run = {}, {}
    for item, _apps, _sources in lists:
        path = os.path.join(OUT_DIR, item["updates"])
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                data = last_run[item["updates"]] = json.load(fh)
            for entry in (data.get("apps") or {}).values():
                previous.update(entry.get("sources") or {})

    wanted = sorted({s for _item, _apps, sources in lists for lines in sources.values() for s in lines
                     if s.split(" ", 1)[0] in LOOKUPS})
    offline = "--offline" in args
    found, failed = look_up(wanted, previous, now, offline)
    if wanted and not offline and len(failed) == len(wanted):
        print("Every lookup failed; leaving the files as they are", file=sys.stderr)
        return 1

    for item, apps, sources in lists:
        last = last_run.get(item["updates"]) or {}
        # Which folders hold more than one add-on's installer
        folder_count = {}
        for entry in apps:
            for path in installer_paths(entry):
                folder = path.split("/", 1)[0]
                folder_count[folder] = folder_count.get(folder, 0) + 1
        others = other_installers(apps, [a for _item, a, _sources in lists])
        result = {entry["name"]: build_entry(
            entry, sources[entry["name"]], found, folder_count,
            (last.get("apps") or {}).get(entry["name"]) or {},
            last.get("fingerprint", 1) == FINGERPRINT, now, others) for entry in apps}
        out = os.path.join(OUT_DIR, item["updates"])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"schema": SCHEMA, "fingerprint": FINGERPRINT, "apps": result}, fh, indent=1, sort_keys=True)
            fh.write("\n")
        print(f"Wrote {item['updates']}: {len(result)} add-ons")
    print(f"{len(found)}/{len(wanted)} sources, {len(failed)} lookups failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
