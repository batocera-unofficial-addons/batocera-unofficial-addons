"""Build bua-updater-x86_64.tar.gz from updater/, or check a release
against it.

usage: build_bundle.py [OUT]          build (default dist/bua-updater-x86_64.tar.gz)
       build_bundle.py --verify FILE  does FILE hold exactly this source?

The tar inside is reproducible: the same updater/ tree always gives the
same tar bytes (fixed times, owners, modes and order). The gzip around it
can differ between zlib versions, so --verify compares the tar, not the
download's own SHA256."""
import gzip, hashlib, io, os, sys, tarfile
here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, "updater")
verify = len(sys.argv) > 2 and sys.argv[1] == "--verify"
out = None if verify else (sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "dist", "bua-updater-x86_64.tar.gz"))

def check_adapters_only():
    """BUA_ADAPTER_ONLY_V1: refuse to build when anything under
    updater/converted/ is more than a registration adapter. Installs must
    run the app's current installer from the BUA repo; a copy shipped in
    this package goes stale (Sunshine's did, after its repo moved). The
    catalog/build_*_adapters.py generators write full installer copies,
    so trim their output to the adapter block before building."""
    import re
    problems = []
    for root, _dirs, names in os.walk(os.path.join(src, "converted")):
        for n in names:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, here)
            if not n.endswith(".sh"):
                problems.append(f"{rel}: only registration adapters (.sh) belong here")
                continue
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
            ends = [i for i, l in enumerate(lines) if re.match(r"#\s*=====\s*end BUA", l)]
            if "BUA_REGISTRATION_ONLY" not in "\n".join(lines) or not ends:
                problems.append(f"{rel}: no BUA_REGISTRATION_ONLY adapter block")
                continue
            tail = [l.strip() for l in lines[ends[0] + 1:] if l.strip() and not l.strip().startswith("#")]
            allowed = ['echo "BUA updater: this is a registration adapter, not an installer." >&2', "exit 1"]
            if tail != allowed:
                problems.append(f"{rel}: has code after its adapter block (an installer copy?)")
    overlay = open(os.path.join(src, "bua_updater_overlay.py"), encoding="utf-8").read()
    if "BUA_NO_INSTALLER_SWAP_V1" not in overlay:
        problems.append("updater/bua_updater_overlay.py: the install hook must not swap installers (BUA_NO_INSTALLER_SWAP_V1)")
    if problems:
        sys.exit("Not building:\n  " + "\n  ".join(problems))


check_adapters_only()
files = []
for root, dirs, names in os.walk(src):
    dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".ruff_cache", ".git"))
    for n in sorted(names):
        if n.endswith(".pyc"):
            continue
        p = os.path.join(root, n)
        files.append((os.path.relpath(p, src), p))
files.sort()
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
    dirs = set()
    for rel, _ in files:
        parts = rel.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))
    entries = [("updater", None)] + [(f"updater/{d}", None) for d in sorted(dirs)] + [(f"updater/{r}", p) for r, p in files]
    for name, path in entries:
        info = tarfile.TarInfo(name)
        info.mtime = 0; info.uid = info.gid = 0; info.uname = info.gname = "root"
        if path is None:
            info.type = tarfile.DIRTYPE; info.mode = 0o755
            tar.addfile(info)
        else:
            data = open(path, "rb").read()
            info.size = len(data)
            info.mode = 0o755 if os.access(path, os.X_OK) or name.endswith((".sh",)) else 0o644
            tar.addfile(info, io.BytesIO(data))
tar_bytes = buf.getvalue()
tar_sha = hashlib.sha256(tar_bytes).hexdigest()
if verify:
    with gzip.open(sys.argv[2], "rb") as fh:
        released = fh.read()
    if released == tar_bytes:
        print(f"OK: {sys.argv[2]} matches this source ({len(files)} files, tar sha256 {tar_sha})")
        sys.exit(0)
    sys.exit(f"MISMATCH: {sys.argv[2]} is not built from this source "
             f"(its tar sha256 {hashlib.sha256(released).hexdigest()}, source {tar_sha})")
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
with open(out, "wb") as fh:
    with gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0, compresslevel=9) as gz:
        gz.write(tar_bytes)
print(len(files), "files")
print("tar sha256", tar_sha)
print("sha256", hashlib.sha256(open(out, "rb").read()).hexdigest())
