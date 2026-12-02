# BUA updater package

Source for `bua-updater-x86_64.tar.gz`, the package that adds the
version-aware Updater screen to Batocera Unofficial Add-ons.

BUA loads it at startup: `app/bua_installerx86.py` pins one release by URL
and SHA256 (`UPDATER_PACKAGE_URL` / `UPDATER_PACKAGE_SHA256`), installs it
when the installed copy differs, and loads `updater/bua_updater_overlay.py`.
`app/install_x86_new.sh` installs the same release on a fresh BUA install
(`BUA_UPDATER_URL` / `BUA_UPDATER_SHA256`). Without the package BUA runs as
before; a package that fails to load is rolled back.

## Contents

- `updater/bua_updater_overlay.py`: Updater screen, version and installer
  checks, update methods, install hooks.
- `updater/catalog/`: update recipes, the update catalog builder
  (`build_global_update_manifest.py`, run by CI), Switch verification,
  reinstall safety check.
- `updater/converted/`: registration adapters. Each one only reports an
  add-on's version (run with `BUA_REGISTRATION_ONLY=1`); installs always
  run the add-on's current installer from this repo. `build_bundle.py`
  refuses to build if a file here still carries an installer copy,
  because a copy frozen in the package goes stale.
- `updater/integrations/`: optional Switch/Citron Nextendo integration.
- `updater/translation/`: the updater's strings in all 8 languages.
- `updater/tools/bua_update_audit.py`: mock-updates every add-on and
  reports any that cannot be updated.
- `updater/install.py`: post-install step.
- `tests/`: headless checks (`sudo updater-package/tests/run_tests.sh`; on
  a dev machine or CI, not on a Batocera box).
- `pin_release.py`: points BUA at a release (the four pin lines).

## Update data: only from main

The package keeps no update data of its own and saves none on the box.
Each time the Updater scans, it downloads two files from BUA's main
branch into memory:

- `app/update-catalog.json`: for every add-on, where it is downloaded
  from and how its version is read;
- `app/latest-versions.json`: the latest GitHub release of every upstream
  project, refreshed hourly by `.github/workflows/latest-versions.yml`, so
  boxes don't call the GitHub API.

If either can't be downloaded, the Updater says it can't check for updates
right now; it never falls back to an older copy.

`app/update-catalog.json` lists, for every add-on, where it is downloaded
from and how its version is read. The Updater package workflow rebuilds it
on every push to main that changes an installer or `app/apps_x86.json`, so
new add-ons and installer fixes reach the Updater without a package
release. Pull requests fail when an add-on has no update tracking: either
its installer calls `bua_register` after a successful download, or the
catalog can tell where it comes from (exceptions, with reasons, in
`.github/update-catalog/no-update-tracking.txt`).

## Release

Package releases come only from this folder on main, through
`.github/workflows/updater-package.yml`:

1. Merge the package change into main through a normal PR.
2. Push a tag `updater-vN` on that main commit, or run the workflow by hand
   with the tag name.
3. The workflow runs the tests, builds the package, publishes release
   `updater-vN` with its SHA256, checks the download, and opens the PR that
   pins BUA to it. Merge that PR; boxes update the next time BUA opens.

## Build and verify by hand

```
python3 updater-package/build_bundle.py            # dist/bua-updater-x86_64.tar.gz
python3 updater-package/build_bundle.py --verify bua-updater-x86_64.tar.gz
```

The tar inside the package is reproducible: the same `updater/` tree always
gives the same tar bytes. The gzip around it can differ between zlib
versions, so `--verify` compares the tar. To check a release, check out its
tag and verify the downloaded file against that source.
