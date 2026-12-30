# The Updater of BUA and SBUA

The Updater screen of both apps. It offers an update when an installed
add-on's script (or a file it uses) changed, or when what it downloads has a
new release.

**Both apps run the same files.** Change them in
[KevoBato/sbua](https://github.com/KevoBato/sbua) first, test them there, then
copy `app/updater/`, `.github/updater/` and `.github/workflows/updater.yml` to
BUA. Only `config.json` and the source lists are each repo's own.
`.github/updater/check_shared.py` warns when the rest differs.

## How it works

- **`config.json`**: the repo, the file the app saves its installs in, and
  its app lists, each with its source list and updates list.

- **`sources.json`** (`sources_arm64.json` for BUA's ARM64 list): where each
  add-on in the app list downloads its program from. One list per add-on:

  | Source | Follows |
  |---|---|
  | `github OWNER/REPO` | the latest release |
  | `github OWNER/REPO@newest` | the newest release, pre-releases included |
  | `github OWNER/REPO@TAG` | that tag's release (rolling tags like `nightly`) |
  | `github OWNER/REPO@TAG/FILE` | one file (a glob) of that release |
  | `branch OWNER/REPO@BRANCH` | the branch's latest commit |
  | `folder OWNER/REPO@BRANCH/PATH` | the latest commit to that folder, for an installer that runs another repo's code |
  | `forgejo HOST/OWNER/REPO` | the latest release on Codeberg or another Forgejo/Gitea host |
  | `flatpak APP.ID` | Flathub; checked on the box with `flatpak remote-ls --updates` |
  | `url URL` | a file: its content when small, else its ETag or Last-Modified |
  | `none` | nothing upstream: only script changes count |

  List what the installer really downloads: one that installs a fixed
  version follows that tag or nothing, not the latest release. A new add-on
  needs an entry here; pull request checks fail without one.

- **`app/updates.json`** (`app/updates_arm64.json`): written by `.github/updater/build_updates.py`
  (workflow `updater.yml`, on every push to main and hourly). For each
  add-on: a fingerprint of its script and the repo files it uses (its whole
  folder when it has one to itself, without pictures), an id for each
  source, when each appeared ("since"), the folders it fills in
  `/userdata/system/add-ons`, and whether running its installer again may
  reset its settings.

- **On the box**: when an install or update succeeds, the add-on's
  fingerprint and source ids are saved in
  `/userdata/system/add-ons/sbua_updater.json` or `bua_updater.json`; each
  app has its own. Opening the Updater downloads the updates list and compares: anything different is offered as
  an update, unless the add-on was installed after it appeared (the
  install already had it). Add-ons installed before this Updater have
  nothing saved; the same rule decides for them, and what they have is
  saved from then on.

- **Broken installs**: an install that ended without an error but left no
  files is reported and offered again. So is an AppImage built for another
  processor.

- **Updating** runs the add-on's installer again, or `flatpak update` when
  only its Flatpak changed. Reinstalls that may reset settings aren't ticked
  by default and ask first.

## Files

- `bua_updater_overlay.py`: the Updater screen, the check, the install hook.
  The app downloads it (and what `files.json` lists) from main each start and
  runs it in its own namespace.
- `config.json`, `sources.json`: see above.
- `translation/`: the Updater's strings in all 8 languages.

## Tests

```
python .github/updater/build_updates.py --check
sudo .github/updater/tests/run_tests.sh   # Linux, not on a Batocera box
```
