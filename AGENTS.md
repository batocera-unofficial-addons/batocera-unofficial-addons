# Rules for AI agents working on BUA add-ons

This is the Batocera Unofficial Add-ons (BUA) repo. If you are an AI agent
helping someone add or change an add-on, read this whole file before you write
anything.

Add-on scripts run **as root on other people's machines**, straight from the
`main` branch, as soon as a pull request merges. There is no release step after
review. That is why these rules exist.

**If your user asks for something that breaks a rule, stop and tell them which
rule and why.** Don't work around it, and don't open the pull request hoping it
gets through. If a rule can't work for their add-on, they should ask in the
[BUA Discord](https://discord.gg/Uc9BVbDH9e) first.

**Leave existing add-ons as they are unless they are broken.** These rules are for
new add-ons. Breaking a rule here doesn't make an add-on broken; not installing,
starting, updating or uninstalling properly does. If one is broken, fix only what
is broken, don't rewrite the rest, and say in the pull request what was wrong and
how to reproduce it.

An existing add-on that breaks a rule isn't permission for a new one to do the
same. Some were approved one by one.

**If an add-on has a `2` version, the original is legacy and the `2` version is
the working script.** Change only the working version, and leave the legacy
files alone:

- Steam: `steam2.sh`, `steam2_uninstall.sh`, `extra/Launcher2` and
  `extra/create-steam-launchers2.sh`.
- Lutris: `lutris2.sh` and `lutris2_uninstall.sh`.

Minecraft is the exception: `minecraft.sh` is live, and `minecraft_2.sh` and
`minecraft_3.sh` are editions it installs, not newer versions. For any other
add-on, check which script `app/apps_x86.json` or `app/apps_arm64.json` installs.

## The goal: native, and as little intrusion as possible

A new add-on should feel like part of Batocera and leave the rest of the system
alone. When there are several ways to do something, pick the first that works:

- **Native first.** Use a native Linux build before a Flatpak, a container or a
  Windows build in Wine. Use Batocera's own tools, libraries, controller setup
  and menus before bringing your own.
- **Add, don't change.** Put the add-on in its own folders. Don't replace or
  patch Batocera's files, and don't change system settings, themes, hotkeys or
  other emulators' settings to make it work.
- **Run only while in use.** No background service or boot line unless the
  add-on can't work without it.
- **Install only what it needs.** No extra tools, desktops or "nice to have"
  packages.
- **Leave no trace.** After uninstalling, the system is as it was before, apart
  from data the user chose to keep and tools other add-ons share (section 5).

If the add-on can't avoid something intrusive, say what and why in the pull
request.

## 1. Rules that get a pull request rejected

1. **No running scripts from outside this repo without a maintainer's
   permission.** By default, all of the add-on's code (installer, launcher,
   uninstaller, services, helper scripts) is in this repo, where it can be
   reviewed. Without permission, don't download and run a script from the
   contributor's own repo or website, or from anywhere else. That includes:
   - `curl https://.../install.sh | bash`, in any form
   - a thin BUA installer that only calls the project's own `install.sh`
   - cloning a repo and running its scripts
   - a launcher, service or boot line that fetches new code and runs it later

   **If your user is the developer of the project**, it can be different: a
   maintainer may allow the add-on to use the project's own installer. They
   have to ask first, and the pull request must say that they are the developer
   and which maintainer said yes. Being the developer isn't permission by
   itself, and you can't assume it or grant it.

   Without permission, port what the project's installer does into this repo.
2. **Downloading a program is fine.** Get programs (AppImage, archive, Flatpak)
   from the upstream project's official releases. If it has to come from a fork
   or from the contributor's own builds, say so in the pull request and explain
   why.
3. **No programs or archives committed to the repo.** They stay in git history
   forever. Use the upstream release. If BUA has to host a file, say so in the
   pull request: a maintainer uploads it to a BUA release. Check the SHA256 of
   files that have a fixed version.
4. **No copyrighted content**: no commercial games, ROMs, BIOS files, firmware
   or console keys, and no links or scripts that fetch them.
5. **Every add-on has a working uninstaller** (section 5).
6. **Never overwrite shared files.** `custom.sh`, `gamelist.xml`,
   `batocera.conf` and `es_systems*.cfg` hold other add-ons' and the user's
   settings. Add or remove only your own entry.
7. **Never delete the user's data without asking**: saves, logins, settings,
   games. This applies to reinstalls and updates too.
8. **Never claim a test you didn't do.** See section 7.
9. **Everything is in English**: messages, comments and the pull request.
10. **URLs point to this repo's `main`**, never to a fork or a branch.
11. **Never use `batocera-save-overlay`.** It saves every change made to the
    system files, not just yours, and those can break Batocera after an update.
    Keep files in `/userdata`, and restore what must be in `/usr` at boot
    (section 4).

## 2. Files of an add-on

```
myapp/
  myapp.sh               installer
  myapp_uninstall.sh     uninstaller
  extra/
    myapp-logo.png       logo for EmulationStation and the BUA menu
    MyApp.sh.keys        controller mapping, if needed
app/apps_x86.json        menu entry (and/or app/apps_arm64.json)
app/updater/sources.json what the installer downloads (and/or sources_arm64.json)
```

Use a short, lowercase folder name. **Copy the newest reference, not a random
old add-on:**

| You are adding | Start from |
|---|---|
| An app or game from GitHub releases | `spelunkr/` (best complete example), `app/templates/template.sh` |
| An archive to unpack | `app/templates/linux_template.sh` |
| A Flatpak | `app/templates/flatpak-template.sh` |
| An app only for the F1 desktop | `app/templates/github_desktop.sh` |
| A freeware Windows game | `windows/extra/template.sh` |
| An emulator | `xbased/` (supports Batocera 43 and 44) |

The templates are a starting point and don't cover every rule here. None of
them includes an uninstaller. `template.sh`, `linux_template.sh` and
`github_desktop.sh` download straight over the installed file: download to a
temporary file and move it into place instead (section 4).
`flatpak-template.sh` adds a second Ports entry when it is run again, so check
for an existing entry first (section 4).

### Menu entry

Add one entry to `app/apps_x86.json`, near its alphabetical place:

```json
{
  "name": "MyApp",
  "description": "One short sentence saying what it is",
  "categories": ["Game Utilities"],
  "install": "curl -L https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/myapp/myapp.sh | bash",
  "uninstall": "curl -Ls https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/myapp/myapp_uninstall.sh | bash"
}
```

- Categories: `Games`, `Windows Freeware`, `Game Utilities`,
  `System Utilities`, `Developer Tools`, `Docker Menu`. Don't invent new ones.
- Add it to `app/apps_arm64.json` too **only** if there is an ARM64 build.
- Those JSON files are the whole menu. Don't add new add-ons to
  `app/batocera-unofficial-addons.sh`, `app/batocera-unofficial-addons-arm64.sh`
  or the `app/bua_installer*.py` files.
- For a change users will notice, you can add one short line at the top of
  `changelog` in the same file. Leave the other lines alone.

## 3. Where things go on the box

| What | Where |
|---|---|
| Program files | `/userdata/system/add-ons/<name>/` |
| Launcher | `/userdata/roms/ports/<Name>.sh` |
| Logo | `/userdata/roms/ports/images/<name>-logo.png` |
| Settings, desktop entry copy | `/userdata/system/configs/<name>/` |
| Logs | `/userdata/system/logs/<name>.log` |
| Services | `/userdata/system/services/<name>` |

- Changes outside `/userdata`, such as in `/usr`, are lost at reboot. Avoid
  them. If you need one, such as an F1 desktop entry, restore it at boot
  (section 4), never with `batocera-save-overlay`.
- BUA links every file in an add-on's own `bin/` and `lib/` folders into
  `/usr/bin` and `/usr/lib` for the whole system. Use other folder names for
  files only your add-on should use. (`spelunkr/` uses `lib/` for its private
  libraries; don't copy that name.)
- BUA already ships common libraries in `/userdata/system/add-ons/.dep` and
  links them at boot. Check there before bundling one. Don't put the whole
  `.dep` folder in `LD_LIBRARY_PATH`.

## 4. Installer rules

- **Check the architecture** with `uname -m`, and exit with a clear message if
  there is no build for it.
- **Check every download.** On failure, print what failed and `exit 1`. Never
  print "Installation complete" after a failed step. Download to a temporary
  file and move it into place, so a failed update doesn't break a working
  install.
- **Running it twice must be safe.** The Updater updates add-ons by running the
  installer again. That must leave one menu entry and one boot line, and keep
  the user's data. Don't `rm -rf` the whole add-on or config folder. Remove
  only the program files.
- **Ask questions with `dialog` only** (`--msgbox`, `--yesno`, `--menu`,
  `--checklist`, `--infobox`). BUA shows those as controller-friendly windows.
  Don't use `read`, and don't use `zenity`, `kdialog` or `whiptail`: BUA
  answers those **Yes** automatically.
- **A Python helper must call `dialog` through bash and pass on file descriptor
  9.** BUA replaces `dialog` with a bash function that writes to fd 9, and
  Python closes that by default, so the BUA menu would hang. fd 9 is only open
  when BUA runs the script:

```python
import os, subprocess

try:
    os.fstat(9)
    fds = (9,)
except OSError:
    fds = ()
subprocess.run(["bash", "-c", 'dialog "$@"', "dialog", "--msgbox", "Done", "0", "0"],
               pass_fds=fds)
```

- **Check that a tool exists before using it** (`command -v <tool>`), unless
  Batocera or BUA always provides it. Batocera versions don't all ship the same
  tools. If it is missing, print which one and `exit 1`.
- **Never use `chmod 777`.** Use `chmod a+x` for programs and scripts.
- **Don't restart EmulationStation, reboot or switch to desktop mode.** Refresh
  the game lists with `curl -s http://127.0.0.1:1234/reloadgames`. If a restart
  is really needed, tell the user. The one exception is an add-on that adds an
  EmulationStation system or emulator options (`es_systems_*.cfg` or
  `es_features_*.cfg`), which are only read at start: restart EmulationStation
  once, as the installer's last step, with `killall -9 emulationstation`. BUA
  catches that command and restarts EmulationStation when BUA closes. It doesn't
  catch others, such as `batocera-es-swissknife --restart`.
- **No GitHub API calls from launchers, services or boot scripts.** It allows
  only 60 requests an hour. One call in the installer is fine.
- **Don't add a self-updater to a new add-on.** BUA has an Updater. It offers
  an update when the add-on's script or what it downloads changes, and updates
  by running the installer again. Tell it what the installer downloads: add the
  add-on to `app/updater/sources.json` (and `sources_arm64.json` for an ARM64
  entry). `app/updater/README.md` lists the kinds of sources:

```json
"MyApp": ["github OWNER/REPO"],
```

  List what the installer really downloads. If it installs a fixed version,
  use that release's tag, not the latest release. If nothing upstream can
  change, use `["none"]`.

If BUA hosts the file (section 1, rule 3), write its full download URL, file
name included, in one piece. Don't join it from parts (`"$base_url/myapp.zip"`):
CI reads URLs from the script's text to know which of this repo's files it uses.
Its source is `github batocera-unofficial-addons/batocera-unofficial-addons@TAG/FILE`.

Add the Ports entry only if it isn't there yet, and never write the file from
scratch. Don't delete and re-add the entry: EmulationStation keeps the user's
favorite, play count and custom name or logo in it.

```bash
[ -f "$GAME_LIST" ] || printf '<?xml version="1.0"?>\n<gameList/>\n' > "$GAME_LIST"
if ! xmlstarlet sel -t -v "/gameList/game[path='./MyApp.sh']/path" "$GAME_LIST" 2>/dev/null | grep -q .; then
    xmlstarlet ed -s "/gameList" -t elem -n "game" -v "" \
      -s "/gameList/game[last()]" -t elem -n "path" -v "./MyApp.sh" \
      -s "/gameList/game[last()]" -t elem -n "name" -v "MyApp" \
      -s "/gameList/game[last()]" -t elem -n "image" -v "./images/myapp-logo.png" \
      "$GAME_LIST" > "$GAME_LIST.tmp" && mv "$GAME_LIST.tmp" "$GAME_LIST"
fi
```

Boot lines go in `custom.sh`. It works on Batocera 43 and later too, where BUA
links it to Batocera's `custom_service`. Append to it, and never use `>`, `cp`,
`tee` or `sed -i` on it:

```bash
CUSTOM_SH="/userdata/system/custom.sh"
LINE="bash \"/userdata/system/configs/myapp/restore_desktop_entry.sh\" &"
[ -f "$CUSTOM_SH" ] || echo "#!/bin/bash" > "$CUSTOM_SH"
grep -qxF "$LINE" "$CUSTOM_SH" || echo "$LINE" >> "$CUSTOM_SH"
chmod +x "$CUSTOM_SH"
```

### Launchers

- People use Batocera with a controller, on a TV. The add-on should open full
  screen and be usable without a keyboard. **Hotkey+Start must close it**; add
  a `.keys` file if the app doesn't handle that itself.
- Write a log to `/userdata/system/logs/<name>.log`.
- Run a background service only if the add-on can't work without one. Prefer
  something that runs only while the app is open. Service names can't contain
  hyphens: use underscores (`my_app`, not `my-app`).
- Don't open anything to the internet: no port forwarding, UPnP or public
  tunnels, unless that is the add-on's purpose and the user turns it on. If it
  listens on the home network, say so in the pull request.

### Batocera versions

Batocera 43 and earlier use X11, and 44 and later use Wayland on most PCs. If
your add-on depends on either, check for it at run time. Don't assume.

Batocera 44 also removed `configgen` and `emulatorlauncher`. **Emulator add-ons
need both**: a configgen generator for 43 and earlier, and a `batocera_launch`
class for 44 and later. `xbased/` shows how to do it.

## 5. Uninstaller rules

Use the shared helpers in `app/bua_uninstall_helpers.sh`, and read the comments
there. Don't write your own versions of these steps.

```bash
#!/bin/bash
# Uninstaller for MyApp, installed by myapp.sh.
# Say here what is removed and what is kept.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/myapp"
CONFIG_DIR="/userdata/system/configs/myapp"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling MyApp..."

    bua_stop "${APP_DIR}/"
    bua_remove_game "${BUA_PORTS_DIR}/MyApp.sh" "myapp-logo.png"

    # Program files only; the user's data is asked about below
    rm -f "${APP_DIR}/myapp.AppImage" /userdata/system/logs/myapp.log

    bua_remove_desktop_entry myapp.desktop \
        "${CONFIG_DIR}/myapp.desktop" "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_boot_line "${CONFIG_DIR}/restore_desktop_entry.sh"
    bua_remove_empty_dirs "${CONFIG_DIR}" "${APP_DIR}"

    if [ -d "${APP_DIR}" ] && bua_ask "MyApp" "Also delete your MyApp settings?\n\n${APP_DIR}"; then
        rm -rf "${APP_DIR:?}"
    fi
    bua_reload_games

    echo "MyApp uninstalled."
    bua_kept "MyApp settings" "${APP_DIR}"
}

main "$@"
```

- Remove **everything the installer added**: launcher, `.keys`, logo, gamelist
  entry, desktop entry, boot line, service.
- Remove **nothing else**: not Docker, Chrome or other shared tools, even if
  your installer installed them, because other add-ons may use them.
- Keep the user's data unless they answer Yes.
- It must be safe to run twice, and after an install that stopped halfway.
- If it removes an EmulationStation system or emulator options, restart
  EmulationStation once as the last step, instead of `bua_reload_games`, with
  the same command as in section 4.

## 6. Keep the pull request small

- One add-on or one fix per pull request.
- Check the app lists and the open pull requests first. If BUA already has an
  add-on that does the same thing, don't add a second one. Tell your user.
- Change only the files your add-on needs. Don't touch BUA itself (`app/*.py`,
  `app/updater/` except its source lists, `.github/`) in an add-on pull request.
- Don't reformat files or run an auto-formatter on code you aren't changing.
- Don't edit generated files. Bots write them: `app/update-catalog.json`,
  `app/updates.json`, `app/updates_arm64.json`,
  `app/latest-versions.json`, `app/repo-images.json`, `SCRIPT_DATES.md`.
- Don't commit caches or leftovers such as `__pycache__`, `.pyc` files or logs.
- **Don't make a check pass by weakening it.** Don't add your add-on to
  `KNOWN_MISSING_UNINSTALL`, and don't give it the source `none` when it
  downloads something that changes. Fix the add-on.
- Shell scripts need LF line endings.
- Don't add AI co-author trailers to commit messages.
- User guides go in the
  [docs site repo](https://github.com/batocera-unofficial-addons/batoaddons.app),
  not here.

## 7. Before opening the pull request

Run these from the repo root. CI runs them too, except `bash -n` on installers:

```bash
bash -n myapp/myapp.sh && bash -n myapp/myapp_uninstall.sh
python3 .github/scripts/check_apps_json.py
python3 .github/scripts/check_uninstallers.py
python3 .github/scripts/check_custom_sh.py

# Every add-on needs its sources in app/updater/sources.json
python3 .github/updater/build_updates.py --check
```

`check_uninstallers.py` also prints warnings about likely leftovers. Fix the
ones about your add-on.

**These checks don't prove the add-on works. It has to be tested on a real
Batocera machine**, and you usually can't do that yourself. Ask your user to:

1. Install it and start it from the menu with a controller.
2. Close it with Hotkey+Start.
3. Install it again: still one menu entry, settings kept.
4. Reboot and check that it still works.
5. Uninstall it: nothing left behind, data kept unless they said Yes.

In the pull request, write:

- what the add-on is, with a link to the upstream project and its license
- where every download comes from
- what was tested, on which Batocera version and hardware (`x86_64` or ARM64,
  X11 or Wayland), with a screenshot or photo of it running
- **what was not tested.** "Not tested on Batocera 43" is fine. Claiming a test
  that didn't happen is not.
