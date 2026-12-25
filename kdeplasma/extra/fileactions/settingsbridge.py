"""Batocera's settings for KDE Plasma: the Batocera Settings app, its pages in
System Settings, and the Batocera Bluetooth tray icon ask through this.

Request (a line in fileactions.py's pipe, from /usr/local/bin/batocera-ask):
    {"ask": "<operation>", "id": "<16-32 hex>", ...arguments}
Reply: <container>/var/lib/batocera-file-actions/replies/<id>.json, which
batocera-ask waits for and prints. Replies never hold passwords (Wi-Fi key,
root password...).

Every operation uses Batocera's own tools and batocera.conf, as
EmulationStation's menus do, so a change made in Plasma shows in
EmulationStation and the other way round:
  conf.get      batocera.conf values (secrets left out)
  conf.set      batocera-settings-set (plasma may write batocera.conf anyway)
  audio.*       batocera-audio
  display.*     batocera-resolution (asks labwc, the real screen); the
                settings are saved for EmulationStation, which applies them.
                Also Plasma's own scale, applied now (kdeplasma-apps.py)
  services.*    batocera-services
  system.*      hostname, batocera-timezone, batocera-keyboard
  bt.*          batocera-bluetooth and its agent (pairing, scanning)
"""
import glob
import json
import os
import re
import subprocess
import threading
import time

CONF = "/userdata/system/batocera.conf"
REPLIES = "/var/lib/batocera-file-actions/replies"
SECRET = re.compile(r"(key|pass|password|token|secret|psk)$|\.key\d*$", re.I)
KEY_RE = re.compile(r"[A-Za-z0-9_.\-\[\]\"]+")
ID_RE = re.compile(r"[0-9a-f]{16,32}")
LABWC = {"WAYLAND_DISPLAY": "wayland-0", "XDG_RUNTIME_DIR": "/var/run"}
# Services that keep these very pages working

_root = None
_put = None
_apps = None  # kdeplasma-apps.py, for Plasma's scale


def sh(args, timeout=30, env=None):
    e = dict(os.environ, LC_ALL="C", **(env or {}))
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=e)
        return r.stdout, r.returncode
    except (OSError, subprocess.TimeoutExpired):
        return "", 1


def out(args, timeout=30, env=None):
    return sh(args, timeout, env)[0].strip()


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


def setting(key, value):
    if not KEY_RE.fullmatch(key) or any(c in str(value) for c in "\n\r\0"):
        raise ValueError("That setting cannot be saved.")
    sh(["batocera-settings-set", key, str(value)])


def pairs(text):
    """Tab-separated "id<TAB>name" lines."""
    res = []
    for line in text.splitlines():
        if "\t" in line:
            i, n = line.split("\t", 1)
            res.append({"id": i, "name": n})
        elif line.strip():
            res.append({"id": line.strip(), "name": line.strip()})
    return res


# ------------------------------------------------------------------ ops

def op_conf_get(req):
    c = conf()
    keys = req.get("keys")
    if isinstance(keys, list):
        c = {k: c[k] for k in keys if isinstance(k, str) and k in c}
    return {"values": {k: v for k, v in c.items() if not SECRET.search(k)}}


def op_conf_set(req):
    setting(req["key"], req.get("value", ""))
    return {"message": "Saved."}


def op_audio_state(req):
    vol = out(["batocera-audio", "getSystemVolume"])
    return {"devices": pairs(out(["batocera-audio", "list"])),
            "device": (out(["batocera-audio", "get"]).split("\t") + [""])[0] or conf().get("audio.device", "auto"),
            "profiles": pairs(out(["batocera-audio", "list-profiles"])),
            "profile": (out(["batocera-audio", "get-profile"]).split("\t") + [""])[0],
            "volume": int(vol) if vol.isdigit() else 0,
            "mute": out(["batocera-audio", "getSystemMute"]) == "yes"}


def op_audio_set(req):
    if "device" in req:
        dev = str(req["device"])
        if dev not in [d["id"] for d in pairs(out(["batocera-audio", "list"]))]:
            raise ValueError("That audio output is not available.")
        setting("audio.device", dev)
        sh(["batocera-audio", "set", dev])
    if "profile" in req:
        prof = str(req["profile"])
        if prof not in [p["id"] for p in pairs(out(["batocera-audio", "list-profiles"]))]:
            raise ValueError("That audio profile is not available.")
        setting("audio.profile", prof)
        sh(["batocera-audio", "set-profile", prof])
    if "volume" in req:
        v = max(0, min(100, int(req["volume"])))
        setting("audio.volume", v)
        sh(["batocera-audio", "setSystemVolume", str(v)])
    if "mute" in req:
        sh(["batocera-audio", "setSystemVolume", "mute" if req["mute"] else "unmute"])
    return op_audio_state({})


def op_display_state(req):
    c = conf()
    modes = []
    for line in out(["batocera-resolution", "listModes"], env=LABWC).splitlines():
        if ":" in line:
            i, n = line.split(":", 1)
            modes.append({"id": i, "name": n})
    outputs = [o for o in out(["batocera-resolution", "listOutputs"], env=LABWC).splitlines() if o.strip()]
    return {"modes": [{"id": "auto", "name": "Automatic"}] + modes,
            "mode": c.get("es.resolution", "auto") or "auto",
            "current": out(["batocera-resolution", "currentResolution"], env=LABWC),
            "outputs": outputs,
            "output": c.get("global.videooutput", "") or out(["batocera-resolution", "currentOutput"], env=LABWC),
            "rotate": c.get("display.rotate", "0") or "0",
            "vrr": c.get("display.vrr", "0") == "1",
            "scale": _apps.saved_scale() or "1" if _apps else "1",
            "scales": list(_apps.SCALES) if _apps else ["1"]}


def op_display_set(req):
    if "scale" in req:
        value = str(req["scale"])
        if not _apps or value not in _apps.SCALES:
            raise ValueError("Unknown scale.")
        _apps.change_scale(value)
        st = op_display_state({})
        st["message"] = "Plasma's scale set."
        return st
    if "mode" in req:
        m = str(req["mode"])
        if m == "auto":
            setting("es.resolution", "")
        else:
            setting("es.resolution", m)
    if "output" in req:
        o = str(req["output"])
        if o not in out(["batocera-resolution", "listOutputs"], env=LABWC).split():
            raise ValueError("Unknown screen.")
        setting("global.videooutput", o)
    if "rotate" in req:
        r = str(req["rotate"])
        if r not in ("0", "1", "2", "3"):
            raise ValueError("Unknown rotation.")
        setting("display.rotate", r)
    if "vrr" in req:
        setting("display.vrr", "1" if req["vrr"] else "0")
    st = op_display_state({})
    st["message"] = "Saved. EmulationStation uses it from its next start (or restart Batocera)."
    return st


def op_services_state(req):
    svcs = []
    for line in out(["batocera-services", "list", "all"]).splitlines():
        if ";" in line:
            name, flag = line.split(";", 1)
            svcs.append({"name": name, "enabled": flag.strip() == "*",
                         "user": os.path.exists(f"/userdata/system/services/{name}")})
    return {"services": svcs}


def op_services_set(req):
    name, action = str(req["name"]), str(req["action"])
    if action not in ("enable", "disable", "start", "stop", "restart"):
        raise ValueError("Unknown service action.")
    if name not in [s["name"] for s in op_services_state({})["services"]]:
        raise ValueError("No such service.")
    if action in ("enable", "disable"):
        sh(["batocera-services", action, name])
        # EmulationStation starts an enabled service, and stops a disabled one
        sh(["batocera-services", "start" if action == "enable" else "stop", name], 60)
    else:
        sh(["batocera-services", action, name], 60)
    st = op_services_state({})
    st["message"] = f"{name}: {action} done."
    return st


def _timezones():
    zones = []
    base = "/usr/share/zoneinfo"
    for d, _, files in os.walk(base):
        rel = os.path.relpath(d, base)
        if rel.split("/")[0] in ("posix", "right", "Etc") or rel.startswith("."):
            continue
        for f in files:
            z = f if rel == "." else f"{rel}/{f}"
            if "/" in z and re.fullmatch(r"[A-Za-z0-9_+\-/]+", z):
                zones.append(z)
    return sorted(zones)


def op_system_state(req):
    c = conf()
    layout = (out(["batocera-keyboard", "get"]).split() + ["", ""])
    layouts = []
    for line in out(["batocera-keyboard", "list-layouts"]).splitlines():
        p = line.split(None, 1)
        if p:
            layouts.append({"id": p[0], "name": p[1] if len(p) > 1 else p[0]})
    return {"hostname": c.get("system.hostname", "BATOCERA"),
            "timezone": out(["batocera-timezone", "get"]) or c.get("system.timezone", ""),
            "timezones": _timezones(),
            "layout": layout[0], "variant": layout[1],
            "layouts": layouts}


def op_system_variants(req):
    vs = [{"id": "", "name": "Default"}]
    for line in out(["batocera-keyboard", "list-variants", str(req.get("layout", ""))]).splitlines():
        p = line.split(None, 1)
        if p:
            vs.append({"id": p[0], "name": p[1] if len(p) > 1 else p[0]})
    return {"variants": vs}


def op_system_set(req):
    msg = []
    if "hostname" in req:
        h = str(req["hostname"])
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-]{0,62}", h):
            raise ValueError("A host name has letters, digits and dashes only.")
        setting("system.hostname", h)
        msg.append("Host name saved (used from the next restart).")
    if "timezone" in req:
        tz = str(req["timezone"])
        if tz not in _timezones():
            raise ValueError("Unknown time zone.")
        sh(["batocera-timezone", "set", tz])  # saves system.timezone
        msg.append("Time zone set.")
    if "layout" in req:
        lay, var = str(req["layout"]), str(req.get("variant", ""))
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", lay) or not re.fullmatch(r"[A-Za-z0-9_\-]*", var):
            raise ValueError("Unknown keyboard layout.")
        sh(["batocera-keyboard", "set", lay, var])
        setting("system.kblayout", lay)
        setting("system.kbvariant", var)
        msg.append("Keyboard layout set.")
    st = op_system_state({})
    st["message"] = " ".join(msg)
    return st


# ------------------------------------------------------------ bluetooth

_bt = {"scan": None, "scan_until": 0, "busy": "", "message": "", "error": False}
_bt_lock = threading.Lock()
LISTING = "/var/run/bt_listing"
ADDR = re.compile(r"([0-9A-F]{2}:){5}[0-9A-F]{2}")


def _bt_scanning():
    p = _bt["scan"]
    return p is not None and p.poll() is None


def _bt_stop_scan():
    if _bt_scanning():
        sh(["batocera-bluetooth", "stop_live_devices"], 10)
        try:
            _bt["scan"].wait(5)
        except subprocess.TimeoutExpired:
            _bt["scan"].kill()
    _bt["scan"] = None


def op_bt_state(req):
    c = conf()
    show = out(["bluetoothctl", "show"], 5)
    paired = []
    for m in re.finditer(r'<device id="([^"]*)" name="([^"]*)" type="([^"]*)" connected="([^"]*)"',
                         out(["batocera-bluetooth", "list"], 15)):
        paired.append({"addr": m.group(1), "name": m.group(2), "type": m.group(3),
                       "connected": m.group(4) == "yes"})
    found = {}
    if _bt_scanning():
        try:
            with open(LISTING, encoding="utf-8", errors="replace") as f:
                for m in re.finditer(r'<device id="([^"]*)" name="([^"]*)" status="([^"]*)" type="([^"]*)"', f.read()):
                    if m.group(3) == "added":
                        found[m.group(1)] = {"addr": m.group(1), "name": m.group(2), "type": m.group(4)}
                    else:
                        found.pop(m.group(1), None)
        except OSError:
            pass
    known = {p["addr"].upper() for p in paired}
    try:
        status = open("/var/run/bt_status").read().strip() if _bt["busy"] else ""
    except OSError:
        status = ""
    with _bt_lock:
        return {"enabled": c.get("controllers.bluetooth.enabled") == "1",
                "adapter": "Controller" in show,
                "powered": "Powered: yes" in show,
                "paired": paired,
                "scanning": _bt_scanning(),
                "found": [d for a, d in found.items() if a.upper() not in known],
                "busy": _bt["busy"] + (f" ({status})" if status else ""),
                "message": _bt["message"], "error": _bt["error"]}


def _bt_set(busy="", message="", error=False):
    with _bt_lock:
        _bt.update(busy=busy, message=message, error=error)


def _addr(req):
    a = str(req.get("addr", "")).upper()
    if not ADDR.fullmatch(a):
        raise ValueError("Unknown device.")
    return a


def op_bt_set(req):
    if _bt["busy"]:
        raise ValueError("Bluetooth is busy, try again in a moment.")
    action = req.get("action")
    if action == "enable":
        _bt_stop_scan()
        on = bool(req.get("on"))
        _bt_set("Turning Bluetooth on…" if on else "Turning Bluetooth off…")
        sh(["batocera-bluetooth", "enable" if on else "disable"], 60)
        _bt_set()
    elif action == "scan":
        if req.get("on"):
            if not _bt_scanning():
                try:
                    os.unlink(LISTING)
                except OSError:
                    pass
                _bt["scan"] = subprocess.Popen(["batocera-bluetooth", "start_live_devices"],
                                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL, start_new_session=True)
            _bt["scan_until"] = time.monotonic() + 90
        else:
            _bt_stop_scan()
    elif action == "pair":
        target = "input" if req.get("addr") == "input" else _addr(req)
        _bt_stop_scan()

        def pair():
            _bt_set("Pairing…" if target != "input"
                    else "Looking for a controller: put it in pairing mode now…")
            _, rc = sh(["batocera-bluetooth", "trust", target], 120)
            _bt_set(message="Paired." if rc == 0 else "Pairing did not work: try again with the device in pairing mode.",
                    error=rc != 0)
        threading.Thread(target=pair, daemon=True).start()
        time.sleep(0.3)
    elif action in ("connect", "disconnect", "remove"):
        a = _addr(req)
        _bt_set({"connect": "Connecting…", "disconnect": "Disconnecting…", "remove": "Forgetting the device…"}[action])
        _, rc = sh(["batocera-bluetooth", action, a], 40)
        _bt_set(message="" if rc == 0 else f"Could not {action} the device.", error=rc != 0)
    else:
        raise ValueError("Unknown Bluetooth action.")
    return op_bt_state({})


OPS = {"conf.get": op_conf_get, "conf.set": op_conf_set,
       "audio.state": op_audio_state, "audio.set": op_audio_set,
       "display.state": op_display_state, "display.set": op_display_set,
       "services.state": op_services_state, "services.set": op_services_set,
       "system.state": op_system_state, "system.variants": op_system_variants, "system.set": op_system_set,
       "bt.state": op_bt_state, "bt.set": op_bt_set}


# ------------------------------------------------------------- plumbing

def setup(root, put, apps=None):
    global _root, _put, _apps
    _root, _put, _apps = root, put, apps


def _reply(rid, data):
    if not _root or not os.path.isdir(_root + "/usr/bin"):
        return
    d = _root + REPLIES
    if os.path.islink(d):
        os.unlink(d)
    os.makedirs(d, mode=0o755, exist_ok=True)
    _put(f"{REPLIES}/{rid}.json", json.dumps(data))


def request(text):
    try:
        req = json.loads(text)
        rid = req.get("id", "")
        op = OPS.get(req.get("ask"))
    except (ValueError, AttributeError):
        return
    if not isinstance(rid, str) or not ID_RE.fullmatch(rid) or op is None:
        return

    def run():
        try:
            data = op(req)
            data.setdefault("ok", True)
        except (ValueError, KeyError, TypeError) as e:
            data = {"ok": False, "message": str(e) or "That did not work."}
        except Exception as e:  # never leave the app waiting
            data = {"ok": False, "message": f"Batocera: {e!r}"}
        _reply(rid, data)

    threading.Thread(target=run, daemon=True).start()


def tick():
    """Old replies go; a Bluetooth scan stops after 90 s without being asked
    again (the app asks while its page is open)."""
    if _bt_scanning() and time.monotonic() > _bt["scan_until"]:
        _bt_stop_scan()
    if not _root:
        return
    now = time.time()
    for f in glob.glob(_root + REPLIES + "/*.json"):
        try:
            if now - os.path.getmtime(f) > 120:
                os.unlink(f)
        except OSError:
            pass
