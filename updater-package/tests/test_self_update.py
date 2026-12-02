"""BUA's own updater-package self-update (update_updater_package in
app/bua_installerx86.py), with file:// downloads: fresh install, already
current, bad checksum, offline, and the retry pause after a failed
download (an offline box shouldn't wait for the network on every start)."""
import hashlib, os, shutil, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
import pygame  # noqa: F401  (stand-in)

g = {"__name__": "bua_test", "__file__": "bua_installerx86.py"}
exec(compile(open(os.path.join(HERE, "bua_installerx86.py")).read(), "bua_installerx86.py", "exec"), g)
failures = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        failures.append(name)


work = tempfile.mkdtemp(prefix="bua-selfupdate-test-")
package_dir = os.path.join(work, "bua", "updater")
failed_marker = os.path.join(work, "bua", g["UPDATER_PACKAGE_FAILED"])
tarball = os.path.join(work, "bua-updater-x86_64.tar.gz")
builder = os.path.join(os.environ.get("BUA_PACKAGE_DIR", os.path.dirname(HERE)), "build_bundle.py")
subprocess.run([sys.executable, builder, tarball], check=True, capture_output=True)
good_sha = hashlib.sha256(open(tarball, "rb").read()).hexdigest()
good_url = "file://" + tarball
offline_url = "file://" + os.path.join(work, "missing.tar.gz")

downloads = []
real_urlopen = urllib.request.urlopen


def counting_urlopen(url, *a, **k):
    downloads.append(url)
    return real_urlopen(url, *a, **k)


urllib.request.urlopen = counting_urlopen
update = g["update_updater_package"]
# The package's install.py patches Switch launch scripts on a real box;
# here, only check it would run.
post_install = []
g["subprocess"] = type("Subprocess", (), {"run": staticmethod(lambda cmd, **k: post_install.append(cmd))})

# Offline: fails, remembers it, and the next start doesn't try again.
check("offline: not installed", update(offline_url, good_sha, package_dir) is False)
check("offline: failure remembered for this pin", open(failed_marker).read().strip() == good_sha)
downloads.clear()
check("next start within the hour: skipped", update(offline_url, good_sha, package_dir) is False and not downloads)
other_sha = "0" * 64
downloads.clear()
update(offline_url, other_sha, package_dir)
check("a new pin is tried straight away", len(downloads) == 1)
old = time.time() - g["UPDATER_PACKAGE_RETRY_AFTER"] - 60
os.utime(failed_marker, (old, old))
open(failed_marker, "w").write(good_sha + "\n")
os.utime(failed_marker, (old, old))
downloads.clear()
update(offline_url, good_sha, package_dir)
check("after the pause it tries again", len(downloads) == 1)

# Bad checksum: not installed.
os.remove(failed_marker)
check("bad checksum: not installed", update(good_url, other_sha, package_dir) is False
      and not os.path.isdir(package_dir))

# Good download: installed, failure marker cleared.
open(failed_marker, "w").write(good_sha + "\n")
os.utime(failed_marker, (old, old))
check("good download installs the package", update(good_url, good_sha, package_dir) is True
      and os.path.isfile(os.path.join(package_dir, "bua_updater_overlay.py")))
check("install records the package hash",
      open(os.path.join(package_dir, g["UPDATER_PACKAGE_MARKER"])).read().strip() == good_sha)
check("failure marker removed after success", not os.path.exists(failed_marker))
check("post-install step run once", len(post_install) == 1 and post_install[0][-1].endswith("install.py"),
      str(post_install))
downloads.clear()
check("already current: no download", update(good_url, good_sha, package_dir) is False and not downloads)

urllib.request.urlopen = real_urlopen
shutil.rmtree(work, ignore_errors=True)
print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
