#!/bin/bash
# Headless checks for the Updater (app/updater/), run by CI on every pull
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
    rm -f /userdata/system/add-ons/*bua_updater.json /userdata/system/add-ons/bua_packages.json /userdata/system/add-ons/bua_history.json
    rmdir /userdata/system/add-ons/bua /userdata/system/add-ons /userdata/system /userdata 2>/dev/null || true
}
trap cleanup EXIT
mkdir -p /userdata/system/add-ons/bua

# The updates lists for this checkout: script fingerprints from the
# checkout, source ids as main last saw them (no lookups)
mkdir -p "$WORK/app"
cp "$REPO"/app/updates*.json "$WORK/app/" 2>/dev/null || true
BUA_UPDATES_DIR="$WORK" python3 "$REPO/.github/updater/build_updates.py" --offline
export BUA_REPO="$REPO"
export BUA_TEST_UPDATES="$WORK"

cd "$HERE"
status=0
for app in bua_installerx86.py bua_installerarm64.py; do
    [ -f "$REPO/app/$app" ] || continue
    for test in test_*.py; do
        echo "== $test ($app)"
        BUA_TEST_APP="$app" python3 "$test" || status=1
    done
done
exit $status
