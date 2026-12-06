#!/usr/bin/env python3

import platform
import re
import urllib.request
import json
import hashlib


OWNER = "minecraft-linux"
REPO = "appimage-builder"

machine = platform.machine()

if machine in ("x86_64", "amd64"):
    arch_token = "x86_64"
elif machine in ("aarch64", "arm64"):
    arch_token = "arm64"
else:
    raise SystemExit(
        "Unsupported Minecraft Bedrock architecture: "
        + machine
    )


# No GitHub API call (BUA_LATEST_VERSIONS_V1): the latest release's tag
# from where github.com/OWNER/REPO/releases/latest redirects, its files from
# the release's web page. Download URLs come out as the API gave them, so
# identities recorded before don't change.
import html as _html
import urllib.parse as _parse


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 BUA-Updater",
                                                   "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.geturl(), response.read(4 * 1024 * 1024).decode("utf-8", "replace")


final_url, _ = _get(f"https://github.com/{OWNER}/{REPO}/releases/latest")
_found = re.search(r"/releases/tag/([^/?#]+)", final_url)
if not _found:
    raise SystemExit("Minecraft Bedrock release tag unavailable")
_tag = _parse.unquote(_found.group(1))
_, _page = _get(f"https://github.com/{OWNER}/{REPO}/releases/expanded_assets/{_parse.quote(_tag, safe='')}")
_names = []
for _owner, _repo, _t, _name in re.findall(
        r'href="/([^/"]+)/([^/"]+)/releases/download/([^/"]+)/([^/"?#]+)"', _html.unescape(_page)):
    if (_owner.lower(), _repo.lower()) == (OWNER.lower(), REPO.lower()) and _parse.unquote(_t) == _tag:
        _name = _parse.unquote(_name)
        if _name not in _names:
            _names.append(_name)
data = {
    "tag_name": _tag,
    "assets": [{"name": n,
                "browser_download_url": f"https://github.com/{OWNER}/{REPO}/releases/download/"
                                        f"{_parse.quote(_tag, safe='')}/{_parse.quote(n)}"}
               for n in _names],
}


tag = str(
    data.get("tag_name")
    or ""
).strip()

if not tag:
    raise SystemExit(
        "Minecraft Bedrock release tag unavailable"
    )


matches = []

for asset in data.get("assets", []):
    name = str(
        asset.get("name")
        or ""
    )

    download_url = str(
        asset.get("browser_download_url")
        or ""
    )

    lower = name.lower()

    if arch_token.lower() not in lower:
        continue

    if not lower.endswith(".appimage"):
        continue

    if "bookworm" in lower:
        continue

    matches.append(
        (
            name,
            download_url,
        )
    )


if not matches:
    raise SystemExit(
        "No matching Minecraft Bedrock AppImage found"
    )


# BUA effectively expects one matching artifact.
name, download_url = matches[0]


normalized = (
    tag
    + "\n"
    + arch_token
    + "\n"
    + name
    + "\n"
    + download_url
).encode("utf-8")

digest = hashlib.sha256(
    normalized
).hexdigest()


print(tag)

print(
    "minecraft-bedrock:"
    + arch_token
    + ":"
    + tag
    + ":"
    + name
    + ":"
    + digest
)
