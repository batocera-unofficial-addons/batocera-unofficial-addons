#!/bin/bash
# Headless checks for BUA's Updater (app/updater/), run by CI on every pull
# request. Run on a dev machine, a container or CI, NOT on a Batocera box:
# the Updater uses fixed /userdata paths, so this sets up a throwaway
# /userdata and removes what it made.
#   sudo .github/updater/tests/run_tests.sh
# BUA and the Updater are loaded the way a box loads them, through BUA's
# own loader, with every download pointed at this checkout (file://).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
if [ -e /userdata ]; then
    echo "/userdata exists (a Batocera box or a previous run): not touching it." >&2
    exit 2
fi
WORK="$(mktemp -d)"
# Remove only what this script creates; rmdir leaves any folder that
# turned out to hold something else.
cleanup() {
    rm -rf /userdata/system/add-ons/bua/.updater-cache "$WORK"
    rm -f /userdata/system/add-ons/bua_packages.json /userdata/system/add-ons/bua_history.json
    rmdir /userdata/system/add-ons/bua /userdata/system/add-ons /userdata/system /userdata 2>/dev/null || true
}
trap cleanup EXIT
mkdir -p /userdata/system/add-ons/bua

# The update catalog, built the way CI builds it
BUA_LOCAL_REPO="$REPO" BUA_CATALOG_OUTDIR="$WORK/catalog" BUA_REQUIRE_OFFICIAL_JSON=1 \
    python3 "$REPO/.github/updater/build_update_catalog.py" > "$WORK/build.log" 2>&1 \
    || { tail -20 "$WORK/build.log"; exit 1; }
export BUA_REPO="$REPO"
export BUA_TEST_CATALOG="$WORK/catalog/global-update-manifest.json"
# latest-versions.json from the checkout when it has one, else the fixture
if [ -f "$REPO/app/latest-versions.json" ]; then
    export BUA_TEST_LATEST="$REPO/app/latest-versions.json"
else
    export BUA_TEST_LATEST="$HERE/fixtures/latest-versions.json"
fi

cd "$HERE"
status=0
for test in test_*.py; do
    echo "== $test"
    python3 "$test" || status=1
done
exit $status
