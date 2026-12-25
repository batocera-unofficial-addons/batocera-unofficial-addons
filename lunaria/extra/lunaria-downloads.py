#!/usr/bin/env python3
# Turns the apps downloaded with Lunaria's "Find an app on APKPure" into
# entries in EmulationStation's Android list.
#
#   lunaria-downloads.py <rom folder> <stamp file> <gamelist out>
#
# Lunaria saves a download as "<package>-a1B2c3.xapk" (".part" until it is
# complete). For each one newer than the stamp file this drops unfinished
# downloads, renames the file "<package>.xapk" (a new download of the same app
# replaces the old one), and takes the app's name and icon from the XAPK's
# manifest.json and icon.png. The games are written to <gamelist out> as a
# gameList document for EmulationStation's /addgames call; nothing is written
# when there was no new download.
import json
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape

rom_dir, stamp, out = sys.argv[1:4]
since = os.path.getmtime(stamp)
images = os.path.join(rom_dir, "images")
games = []

for name in sorted(os.listdir(rom_dir)):
    path = os.path.join(rom_dir, name)
    if not os.path.isfile(path) or os.path.getmtime(path) < since:
        continue
    if name.endswith(".xapk.part"):
        os.remove(path)
        continue
    if not name.endswith(".xapk"):
        continue
    m = re.fullmatch(r"(.+)-[A-Za-z0-9]{6}\.xapk", name)
    if m:
        target = os.path.join(rom_dir, m.group(1) + ".xapk")
        os.replace(path, target)
        path = target
    package = os.path.basename(path)[:-len(".xapk")]
    title, desc, image = package, "Downloaded from APKPure.", None
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "manifest.json" in names:
                manifest = json.loads(z.read("manifest.json"))
                title = (manifest.get("name") or "").strip() or title
                version = manifest.get("version_name")
                if version:
                    desc = "Downloaded from APKPure (version %s)." % version
            if "icon.png" in names:
                os.makedirs(images, exist_ok=True)
                image = os.path.join(images, package + ".png")
                with open(image, "wb") as f:
                    f.write(z.read("icon.png"))
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print("lunaria-downloads: %s: %s" % (path, e), file=sys.stderr)
    game = "<game><path>%s</path><name>%s</name><desc>%s</desc>" % (
        escape(path), escape(title), escape(desc))
    if image:
        game += "<image>%s</image>" % escape(image)
    games.append(game + "</game>")
    print("lunaria-downloads: %s -> %s" % (path, title))

if games:
    with open(out, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?><gameList>%s</gameList>' % "".join(games))
