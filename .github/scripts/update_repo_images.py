#!/usr/bin/env python3
"""Write app/repo-images.json: every image in the repo with its git blob hash.

BUA's menu uses it to find add-on logos instead of asking the GitHub API for
the repo's file list (60 requests an hour without a token), and to tell when
a logo it saved has changed in the repo: a changed image has a new hash.

Format: {"schema": 1, "images": {"path/in/repo.png": "<git blob sha>", ...}}
Run from the repo root. Writes the file only when its content changes.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

OUT = Path("app/repo-images.json")
IMAGE = re.compile(r"\.(png|jpe?g|webp|gif)$", re.I)


def main() -> int:
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "-z", "HEAD"],
        check=True, capture_output=True,
    ).stdout.decode("utf-8", errors="surrogateescape")

    images = {}
    for record in listing.split("\0"):
        if not record:
            continue
        meta, path = record.split("\t", 1)
        _mode, kind, sha = meta.split()
        if kind == "blob" and IMAGE.search(path):
            images[path] = sha

    text = json.dumps({"schema": 1, "images": dict(sorted(images.items()))},
                      indent=1, ensure_ascii=False) + "\n"
    if OUT.exists() and OUT.read_text(encoding="utf-8") == text:
        print(f"{OUT}: unchanged ({len(images)} images)")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"{OUT}: written ({len(images)} images)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
