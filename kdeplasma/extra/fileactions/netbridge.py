"""Batocera's network in KDE Plasma's system tray.

Plasma's own network applet needs NetworkManager; Batocera runs ConnMan and
keeps its Wi-Fi settings in batocera.conf (EmulationStation > Network
Settings). So Plasma gets a "Batocera Network" tray icon instead
(org.batocera.network), and this side does the work, as root, with
Batocera's own tools:

  - every few seconds while Plasma runs: wired and Wi-Fi state, IP
    addresses and the Wi-Fi networks in range (connmanctl), and the saved
    networks (batocera.conf) go to <container>/var/lib/batocera-file-actions/network.json
    (no passwords in it)
  - requests from the tray icon, through fileactions.py's pipe:
      {"net": "scan"}                        connmanctl scan wifi
      {"net": "wifi", "on": true|false}      batocera-wifi enable|disable
      {"net": "connect", "ssid": s, "key": k}
          as EmulationStation does: a network not saved yet (or a new
          password) is saved as Batocera's Wi-Fi network (wifi.ssid,
          wifi.key, as typed in Network Settings; a network saved in
          wifi2/wifi3 keeps its slot), then batocera-wifi connects to it
      {"net": "disconnect", "ssid": s}       connmanctl disconnect

Plasma's side: the applet, the command it sends requests with
(/usr/local/bin/batocera-network) and, at each Plasma login, a check that
the tray shows this applet instead of Plasma's network applet.
"""
import json
import os
import re
import subprocess
import threading
import time

TICK = 2          # seconds: the pipe is checked at least this often
STATUS_EVERY = 3  # seconds between network snapshots while Plasma runs
CONF = "/userdata/system/batocera.conf"
SLOTS = ("wifi", "wifi2", "wifi3")
APPLET = "/usr/local/share/plasma/plasmoids/org.batocera.network"
CLIENT = "/usr/local/bin/batocera-network"
TRAY_SETUP = "/usr/local/lib/batocera-file-actions/network-tray-setup"
AUTOSTART = "/etc/xdg/autostart/batocera-network-tray.desktop"

_lock = threading.Lock()
_state = {"busy": "", "message": "", "error": False, "dirty": True}
_last = 0.0
_last_scan = 0.0

AUTOSTART_FILE = """[Desktop Entry]
Type=Application
Name=Batocera Network in the tray
Comment=Shows Batocera's network instead of Plasma's NetworkManager applet (kdeplasma-fileactions)
Exec=%s
NoDisplay=true
X-KDE-autostart-phase=2
""" % TRAY_SETUP


def install(put, src):
    changed = False
    for rel, dst, mode in (("plasmoid/metadata.json", APPLET + "/metadata.json", 0o644),
                           ("plasmoid/main.qml", APPLET + "/contents/ui/main.qml", 0o644),
                           ("batocera-network", CLIENT, 0o755),
                           ("network-tray-setup", TRAY_SETUP, 0o755)):
        with open(os.path.join(src, rel), "rb") as f:
            changed |= put(dst, f.read(), mode)
    changed |= put(AUTOSTART, AUTOSTART_FILE)
    return changed


def sh(args, timeout=20):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def conf():
    values = {}
    try:
        with open(CONF, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    values[k.strip()] = v.strip()
    except OSError:
        pass
    return values


def saved_ssids(c):
    return {c[f"{s}.ssid"]: s for s in SLOTS if c.get(f"{s}.ssid")}


def details(service):
    d = {}
    for line in sh(["connmanctl", "services", service], 5).splitlines():
        m = re.match(r"\s+([\w.]+) = (.*)", line)
        if m:
            d[m.group(1)] = m.group(2).strip()
    return d


def services():
    found = []
    for line in sh(["connmanctl", "services"], 5).splitlines():
        if len(line) < 5:
            continue
        svc = line.split()[-1]
        if "_" not in svc:
            continue
        name = line[4:len(line) - len(svc)].strip()
        found.append({"service": svc, "name": name, "flags": line[:3],
                      "kind": svc.split("_", 1)[0]})
    return found


def snapshot():
    c = conf()
    saved = saved_ssids(c)
    techs = sh(["connmanctl", "technologies"], 5)
    status = {"updated": int(time.time()),
              "wifiEnabled": c.get("wifi.enabled") == "1",
              "wifiPresent": "/net/connman/technology/wifi" in techs,
              "wired": None, "wifi": None, "networks": []}
    best = {}
    for s in services():
        online = s["flags"][2:3] in ("O", "R")
        if s["kind"] == "ethernet":
            d = details(s["service"]) if online else {}
            ip = re.search(r"Address=([\d.]+)", d.get("IPv4", ""))
            if status["wired"] is None or online:
                status["wired"] = {"connected": online, "ip": ip.group(1) if ip else ""}
        elif s["kind"] == "wifi" and s["name"]:
            d = details(s["service"])
            try:
                strength = int(d.get("Strength", "0"))
            except ValueError:
                strength = 0
            ip = re.search(r"Address=([\d.]+)", d.get("IPv4", ""))
            net = {"ssid": s["name"], "strength": strength,
                   "secure": any(x in d.get("Security", "") for x in ("psk", "wep", "ieee8021x", "sae")),
                   "connected": online, "saved": s["name"] in saved,
                   "ip": ip.group(1) if ip and online else ""}
            old = best.get(s["name"])
            if not old or net["connected"] > old["connected"] or \
                    (net["connected"] == old["connected"] and strength > old["strength"]):
                best[s["name"]] = net
    nets = sorted(best.values(), key=lambda n: (not n["connected"], not n["saved"], -n["strength"], n["ssid"].lower()))
    status["networks"] = nets
    for n in nets:
        if n["connected"]:
            status["wifi"] = {"ssid": n["ssid"], "ip": n["ip"], "strength": n["strength"]}
            break
    with _lock:
        status.update(busy=_state["busy"], message=_state["message"], error=_state["error"])
    return status


def plasma_running():
    return subprocess.run(["pgrep", "-f", "^/usr/bin/startplasma-waylan[d]"],
                          stdout=subprocess.DEVNULL).returncode == 0


def tick(root, fifo_dir, put):
    global _last
    now = time.monotonic()
    with _lock:
        dirty = _state["dirty"]
    if not dirty and now - _last < STATUS_EVERY:
        return
    if not os.path.isdir(root + fifo_dir) or not plasma_running():
        return
    _last = now
    with _lock:
        _state["dirty"] = False
    put(fifo_dir + "/network.json", json.dumps(snapshot()))


def _set(busy="", message="", error=False):
    with _lock:
        _state.update(busy=busy, message=message, error=error, dirty=True)


def _connected_to(ssid):
    return sh(["batocera-wifi", "connected"], 10).strip() == ssid


def _work(req):
    global _last_scan
    op = req.get("net")
    c = conf()
    if op == "scan":
        # Nothing to find with Wi-Fi off in Batocera's settings (connman's
        # scan then hangs)
        if c.get("wifi.enabled") != "1" or time.monotonic() - _last_scan < 8:
            return
        _last_scan = time.monotonic()
        _set("Looking for Wi-Fi networks…")
        sh(["connmanctl", "scan", "wifi"], 15)
        _set()
    elif op == "wifi":
        on = bool(req.get("on"))
        _set("Turning Wi-Fi on…" if on else "Turning Wi-Fi off…")
        sh(["batocera-wifi", "enable" if on else "disable"], 40)
        if on:
            _set("Looking for Wi-Fi networks…")
            sh(["connmanctl", "scan", "wifi"], 15)
        _set()
    elif op == "connect":
        ssid, key = req.get("ssid"), req.get("key") or ""
        if not (isinstance(ssid, str) and isinstance(key, str)) or not ssid \
                or len(ssid.encode()) > 32 or any(ch in ssid + key for ch in "\n\r\0"):
            _set(message="That network name or password cannot be used.", error=True)
            return
        if key and not (8 <= len(key) <= 63 or re.fullmatch(r"[0-9A-Fa-f]{64}", key)) \
                and not (len(key) in (5, 13)):  # WEP
            _set(message="A Wi-Fi password has 8 to 63 characters.", error=True)
            return
        _set(f"Connecting to {ssid}…")
        slot = saved_ssids(c).get(ssid)
        if slot and key:
            sh(["batocera-settings-set", f"{slot}.key", key])
        if slot:
            sh(["batocera-wifi", "enable"], 40)
        else:
            sh(["batocera-wifi", "enable", ssid, key, c.get("wifi.country", "")], 40)
        sh(["batocera-wifi", "connect", ssid], 40)
        if _connected_to(ssid):
            _set(message=f"Connected to {ssid}.")
        else:
            _set(message=f"Could not connect to {ssid}." + (" Check the password." if key or slot else ""),
                 error=True)
    elif op == "disconnect":
        ssid = req.get("ssid")
        for s in services():
            if s["kind"] == "wifi" and s["name"] == ssid and s["flags"][2:3] in ("O", "R"):
                _set(f"Disconnecting from {ssid}…")
                sh(["connmanctl", "disconnect", s["service"]], 20)
        _set()


_worker = None


def request(text):
    """One request from the tray icon; one runs at a time."""
    global _worker
    try:
        req = json.loads(text)
    except ValueError:
        return
    if not isinstance(req, dict) or req.get("net") not in ("scan", "wifi", "connect", "disconnect"):
        return
    if _worker and _worker.is_alive():
        if req["net"] != "scan":
            _set(_state["busy"], "Busy, try again in a moment.", True)
        return

    def run():
        try:
            _work(req)
        except Exception as e:  # never leave the icon stuck on "busy"
            _set(message=f"Network: {e}", error=True)

    _worker = threading.Thread(target=run, daemon=True)
    _worker.start()
