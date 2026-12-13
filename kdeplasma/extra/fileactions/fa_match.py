"""Batocera file-manager action conditions (the DES-EMA keys PCManFM reads),
shared by Batocera's side (fileactions.py) and Plasma's side (matcher.py).

An action is a dict made by fileactions.py from a .desktop file in
/usr/share/file-manager/actions:
  mimetypes   list, "!" in front excludes; all/all, all/allfiles, inode/directory
  basenames   list of globs, "!" excludes; matchcase says whether case counts
  folders     list of globs for the folder the items are in, "!" excludes;
              a folder also matches its subfolders
  count       SelectionCount, like "==1", ">1", "<3", or None
Every selected item has to match, as in PCManFM.
"""
import fnmatch
import os
import re


def _split(patterns):
    pos = [p for p in patterns if not p.startswith("!")]
    neg = [p[1:] for p in patterns if p.startswith("!")]
    return pos, neg


def _glob(name, pattern, matchcase=True):
    if matchcase:
        return fnmatch.fnmatchcase(name, pattern)
    return fnmatch.fnmatchcase(name.lower(), pattern.lower())


def _list_ok(patterns, test):
    pos, neg = _split(patterns)
    if pos and not any(test(p) for p in pos):
        return False
    return not any(test(p) for p in neg)


def _folder_matches(folder, pattern):
    pattern = pattern.rstrip("/") or "/"
    return _glob(folder, pattern) or _glob(folder, pattern + "/*")


def _count_ok(count, n):
    if not count:
        return True
    m = re.fullmatch(r"\s*(==|=|<|>|<=|>=|!=)?\s*(\d+)\s*", count)
    if not m:
        return True
    op, want = m.group(1) or "==", int(m.group(2))
    return {"==": n == want, "=": n == want, "<": n < want, ">": n > want,
            "<=": n <= want, ">=": n >= want, "!=": n != want}[op]


def _mime_ok(mime, path, is_dir, mime_is_a):
    if mime in ("all/all", "*", "*/*"):
        return True
    if mime == "all/allfiles":
        return not is_dir
    if mime in ("inode/directory", "inode/*"):
        return is_dir
    if is_dir:
        return False
    return mime_is_a(path, mime)


def applies(action, paths, mime_is_a):
    """True when the action belongs in the menu for these paths.
    mime_is_a(path, mime) answers for real MIME types (not all/..., inode/...)."""
    if not paths or not _count_ok(action.get("count"), len(paths)):
        return False
    matchcase = action.get("matchcase", True)
    for path in paths:
        path = path.rstrip("/") or "/"
        is_dir = os.path.isdir(path)
        folder = os.path.dirname(path) or "/"
        name = os.path.basename(path)
        mimes = action.get("mimetypes") or ["all/all"]
        if not _list_ok(mimes, lambda m: _mime_ok(m, path, is_dir, mime_is_a)):
            return False
        if action.get("basenames") and not _list_ok(action["basenames"], lambda p: _glob(name, p, matchcase)):
            return False
        if action.get("folders") and not _list_ok(action["folders"], lambda p: _folder_matches(folder, p)):
            return False
    return True
