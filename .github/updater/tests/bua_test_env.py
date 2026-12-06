"""Shared setup for the Updater's headless tests.

Loads BUA (app/bua_installerx86.py) with a stand-in pygame, then the
Updater through BUA's real loader, with every download pointed at this
checkout instead of GitHub:

  BUA_BASE_URL / UPDATER_BASE_URL -> file://<repo>, file://<repo>/app/updater
  app list                         -> <repo>/app/apps_x86.json
  update catalog                   -> BUA_TEST_CATALOG (built by run_tests.sh)
  latest versions                  -> BUA_TEST_LATEST

Usage: from bua_test_env import g, REPO, UPDATER, APPS, check, failures, finish
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("BUA_REPO") or os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
UPDATER = os.path.join(REPO, "app", "updater")
sys.path.insert(0, os.path.join(HERE, "stubs"))
import pygame  # noqa: E402,F401  (stand-in)

BUA = os.path.join(REPO, "app", "bua_installerx86.py")
g = {"__name__": "bua_test", "__file__": BUA}
exec(compile(open(BUA, encoding="utf-8").read(), BUA, "exec"), g)
g["run_hooks"] = lambda *a, **k: None   # keep startup hooks off this machine
g["BUA_BASE_URL"] = "file://" + REPO
g["UPDATER_BASE_URL"] = "file://" + UPDATER
g["APPS_JSON_URL"] = "file://" + os.path.join(REPO, "app", "apps_x86.json")
g["load_app_tables"]()
APPS = g["APPS"]


def load_updater():
    """Load the Updater the way BUA does, from this checkout."""
    assert g["load_updater_package"](), g["UPDATER_LOAD_ERROR"]
    g["REPO_CATALOG_URL"] = "file://" + os.environ["BUA_TEST_CATALOG"]
    g["LATEST_VERSIONS_URL"] = "file://" + os.environ["BUA_TEST_LATEST"]
    assert g["refresh_update_data"](timeout=5) is None


failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        failures.append(name)


def finish():
    g["_remove_updater_dir"]()
    print("\n%d failure(s)" % len(failures))
    sys.exit(1 if failures else 0)
