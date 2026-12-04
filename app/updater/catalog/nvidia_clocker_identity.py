#!/usr/bin/env python3

import json
import urllib.request

OWNER = "nicolai-6"
REPO = "batocera-nvidia-clocker"
BRANCH = "main"

# No GitHub API call (BUA_LATEST_VERSIONS_V1): the branch's newest commit
# from its public commit feed.
import re as _re

feed_request = urllib.request.Request(
    f"https://github.com/{OWNER}/{REPO}/commits/{BRANCH}.atom",
    headers={"User-Agent": "Mozilla/5.0 BUA-Updater", "Cache-Control": "no-cache"},
)
with urllib.request.urlopen(feed_request, timeout=25) as response:
    feed = response.read(2 * 1024 * 1024).decode("utf-8", "replace")
_commit = _re.search(r"Commit/([0-9a-f]{40})", feed)
data = {"sha": _commit.group(1) if _commit else ""}

sha = str(data.get("sha") or "").strip()

if not sha:
    raise SystemExit(
        "Unable to resolve NVIDIA Clocker main branch SHA"
    )

print("rolling")
print(
    f"github-branch:{OWNER}:{REPO}:{BRANCH}:{sha}"
)
