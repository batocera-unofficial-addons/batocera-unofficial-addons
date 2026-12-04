# BUA Updater

The version-aware Updater screen of Batocera Unofficial Add-ons.

## How it runs

Like `app/bua_installerx86.py` itself, the Updater runs straight from this
repo's main branch. There is no package and no release: what merges here is
what boxes run, the next time BUA starts.

- At start, BUA (`load_updater_package()` in `app/bua_installerx86.py`)
  downloads the files `files.json` lists into a temporary folder, deleted
  when BUA exits, and runs `bua_updater_overlay.py` from it. It replaces
  BUA's built-in Updater screen and registers the install hooks.
- Files the Updater needs only sometimes are downloaded when used: an
  add-on's registration adapter (`converted/`) and the helper files it uses
  (`catalog/*_identity.py`, `catalog/global/integration-configs/`) after an
  install or during a scan, and the Switch/Citron Nextendo integration
  (`integrations/`) at start on boxes with Switch installed.
- If the Updater can't be downloaded, the Updater menu says it can't check
  for updates right now, and tries again the next time it's opened.
- Nothing is kept on the box apart from what installs record
  (`bua_packages.json`) and the Switch check's hashes, which are reused
  only while the server reports the same file.

## Update data

Each Updater scan downloads two files from main into memory:

- `app/update-catalog.json`: for every add-on, where it is downloaded from,
  how its version is read, its registration adapter and the adapter's
  helpers. The Updater workflow (`.github/workflows/updater.yml`) rebuilds
  it on every push to main that changes an installer or `apps_x86.json`.
- `app/latest-versions.json`: the latest GitHub release of every upstream
  project, refreshed hourly by `.github/workflows/latest-versions.yml`, so
  boxes don't call the GitHub API.

If either can't be downloaded, the scan says it can't check for updates
right now; it never falls back to an older copy.

## Contents

- `bua_updater_overlay.py`: the Updater screen, version and installer
  checks, update methods, install hooks.
- `files.json`: what BUA downloads at start.
- `catalog/`: Switch verification (`switch_component_binding.py`,
  `switch_identity.py`), helpers registration adapters call
  (`*_identity.py`), update recipes and blocked sources (`global/`).
- `converted/`: registration adapters. Each one only reports an add-on's
  version (run with `BUA_REGISTRATION_ONLY=1`); installs always run the
  add-on's own installer.
- `integrations/`: the optional Switch/Citron Nextendo integration.
- `tools/check_binary_arch.py`: refuses a downloaded program built for
  another processor before a direct update replaces anything.
- `translation/`: the Updater's strings in all 8 languages.

## CI and tests

`.github/updater/` holds what runs in CI, not on boxes: the catalog builder
(`build_update_catalog.py`), the update-tracking check
(`check_update_catalog.py`, exceptions in `no-update-tracking.txt`) and the
tests. Pull requests that touch the Updater run them:

```
sudo .github/updater/tests/run_tests.sh
```

They load BUA and the Updater through BUA's own loader, with every download
pointed at the checkout. Run them on a dev machine or CI, not on a Batocera
box. Since a merge reaches every box on its next start, test Updater
changes on a box before they merge, and say in the PR what you tried.
