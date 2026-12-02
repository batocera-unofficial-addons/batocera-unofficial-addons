#!/bin/bash
# Headless checks for the updater package. Run on a dev machine, a
# container or CI, NOT on a Batocera box: the overlay uses fixed /userdata
# paths, so this sets up a throwaway /userdata and removes what it made.
#   sudo updater-package/tests/run_tests.sh
# Inside the BUA repo it tests against that checkout (its
# bua_installerx86.py, apps_x86.json and installers); elsewhere it
# downloads them from BUA's main branch.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PACKAGE="$(dirname "$HERE")"
REPO="$(dirname "$PACKAGE")"
if [ -e /userdata ]; then
    echo "/userdata exists (a Batocera box or a previous run): not touching it." >&2
    exit 2
fi
WORK="$(mktemp -d)"
# Remove only what this script creates; rmdir leaves any folder that
# turned out to hold something else.
cleanup() {
    rm -rf /userdata/system/add-ons/bua/updater /userdata/system/add-ons/bua/.updater-cache "$WORK"
    rm -f /userdata/system/add-ons/bua_packages.json /userdata/system/add-ons/bua_history.json
    rmdir /userdata/system/add-ons/bua /userdata/system/add-ons /userdata/system /userdata 2>/dev/null || true
}
trap cleanup EXIT
mkdir -p /userdata/system/add-ons/bua
cp -r "$PACKAGE/updater" /userdata/system/add-ons/bua/updater
find /userdata/system/add-ons/bua/updater -name __pycache__ -prune -exec rm -r {} +
BUILDER="$PACKAGE/updater/catalog/build_global_update_manifest.py"
# The update data the Updater downloads from main, made the way CI makes it
export BUA_CATALOG_OUTDIR="$WORK/catalog"
if [ -f "$REPO/app/apps_x86.json" ] && [ -f "$REPO/app/bua_installerx86.py" ]; then
    echo "Testing against the BUA checkout at $REPO"
    BUA_LOCAL_REPO="$REPO" BUA_REQUIRE_OFFICIAL_JSON=1 python3 "$BUILDER" > "$WORK/build.log" 2>&1 \
        || { tail -20 "$WORK/build.log"; exit 1; }
    cp "$REPO/app/bua_installerx86.py" "$WORK/"
    export BUA_APPS_JSON="$REPO/app/apps_x86.json"
    LATEST="$REPO/app/latest-versions.json"
else
    echo "Testing against BUA's main branch"
    python3 "$BUILDER" > "$WORK/build.log" 2>&1 || { tail -20 "$WORK/build.log"; exit 1; }
    curl -fsSL -o "$WORK/bua_installerx86.py" \
        https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/bua_installerx86.py
    LATEST=""
fi
export BUA_TEST_CATALOG="$WORK/catalog/global-update-manifest.json"
# latest-versions.json from the checkout when it has one, else the fixture
if [ -f "$LATEST" ]; then export BUA_TEST_LATEST="$LATEST"; else export BUA_TEST_LATEST="$HERE/fixtures/latest-versions.json"; fi
cp -r "$HERE/stubs" "$HERE"/test_*.py "$WORK/"
export BUA_PACKAGE_DIR="$PACKAGE"
cd "$WORK"
status=0
for test in test_*.py; do
    echo "== $test"
    python3 "$test" || status=1
done
exit $status
