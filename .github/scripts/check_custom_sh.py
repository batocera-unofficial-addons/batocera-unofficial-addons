#!/usr/bin/env python3
"""Fail when a script overwrites custom.sh instead of adding to it.

custom.sh holds every add-on's boot lines, and on Batocera 43 and later it is
a link to services/custom_service (see app/custom_service_handler), so
overwriting it wipes every other add-on's lines. Add a line with >>, and
create the file only when it is missing:

    [ -f "$CUSTOM_SH" ] || echo "#!/bin/bash" > "$CUSTOM_SH"
    grep -qxF "$LINE" "$CUSTOM_SH" || echo "$LINE" >> "$CUSTOM_SH"

Writing back a filtered copy (grep -v ... > file.tmp; cat file.tmp > file),
as uninstallers remove their own line, is allowed. sed -i is not: it renames
a new file over custom.sh, which replaces the link with a copy.
"""
import re
import subprocess
import sys

PATH = "/userdata/system/custom.sh"
ASSIGN = re.compile(r"""^\s*(?:local\s+|export\s+|readonly\s+)?([A-Za-z_][A-Za-z0-9_]*)=["']?""" + re.escape(PATH) + r"""["']?\s*(?:#.*)?$""")


def target_pattern(names: list[str]) -> str:
    alts = [re.escape(PATH)] + [r"\$\{?" + n + r"\}?" for n in names]
    return r"""["']?(?:""" + "|".join(alts) + r""")["']?(?=[\s;&|)]|$)"""


def problems(path: str, text: str) -> list[str]:
    lines = text.splitlines()
    names = sorted({m.group(1) for l in lines if (m := ASSIGN.match(l))})
    target = target_pattern(names)
    writes = [
        re.compile(r"(?<![>&0-9])>\|?\s*" + target),           # > file (not >>)
        re.compile(r"\btee\s+(?!-a\b|--append\b)" + target),   # tee file (not tee -a)
        re.compile(r"\bcp\b[^;&|]*\s" + target + r"\s*(?:[;&|]|$)"),  # cp src file
    ]
    guard = re.compile(r"\[\[?\s+-[ef]\s+" + target + r"\s+\]\]?\s*\|\|")
    rewrite = re.compile(r"\bcat\s+[\"']?[^\s\"']*tmp", re.IGNORECASE)
    # sed -i / perl -i write a new file and rename it over custom.sh, which
    # turns the link into a separate copy (the handler only repairs that at
    # the next boot)
    in_place = re.compile(r"\b(?:sed|perl)\s+(?:-\S+\s+)*-[a-zA-Z]*i\S*\s.*\s" + target)
    found = []
    for no, line in enumerate(lines, 1):
        code = line.strip()
        if not code or code.startswith("#"):
            continue
        if in_place.search(code):
            found.append(f"{path}:{no}: edits custom.sh with sed -i, which replaces the link to "
                         f"custom_service with a copy; write the result back in place instead "
                         f"(sed ... file > file.tmp && cat file.tmp > file): {code}")
            continue
        if not any(w.search(code) for w in writes):
            continue
        if guard.search(code) or rewrite.search(code):
            continue
        found.append(f"{path}:{no}: overwrites custom.sh, which holds every add-on's boot lines; "
                     f"add to it with >> instead: {code}")
    return found


def main() -> int:
    files = subprocess.run(["git", "ls-files", "*.sh"], capture_output=True, text=True,
                           check=True).stdout.split()
    found = []
    for path in files:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if PATH in text:
            found += problems(path, text)
    for p in found:
        print(p)
    print(f"Checked {len(files)} scripts: {len(found)} overwrite(s) of custom.sh.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
