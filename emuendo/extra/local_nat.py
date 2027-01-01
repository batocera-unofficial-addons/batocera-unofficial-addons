#!/usr/bin/env python3
"""Emuendo local NAT helper (experimental): NAT check responder 2 on the player's own machine.

Mario Kart's network library needs NAT check 2 at a different address from NAT check 1
(the Emuendo server). This answers NAT check 2 on 127.0.0.1, and reports the player's
address and port exactly as NAT check 1 saw them (it asks the server), so the game sees
two consistent answers from two different addresses. No ports are opened anywhere.

Installed by the Emuendo invite as a background service (settings in local_nat.json).
Manual use:  python3 local_nat.py http://192.168.0.221
"""
import http.client
import atexit
import hashlib
import json
import re
import os
import socket
import shutil
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.parse

PORTS = (10025, 10125)
BIND = os.environ.get("EMUENDO_LOCAL_BIND", "127.0.0.1")


def follow_server_address(conf_file, relay_host):
    """When the server has a short name and its home IP changed, point everything this machine keeps
    (relay, the game's server setting, the hosts line) at the new address. At the host's home the
    relay uses a fixed home address, so nothing changes there."""
    try:
        conf = json.load(open(conf_file))
        name = conf.get("server", "")
        if not name or re.match(r"^\d+\.\d+\.\d+\.\d+$", name) or is_private(relay_host):
            return relay_host
        new = socket.gethostbyname(name)
    except (OSError, ValueError):
        return relay_host
    if new == relay_host:
        return relay_host
    log("The server's address changed: %s -> %s; updating this machine" % (relay_host, new))
    conf["relay"] = new
    try:
        json.dump(conf, open(conf_file, "w"), indent=2)
    except OSError:
        pass
    for path in [x for p in conf.get("overrides", []) for x in (p, p + ".off")]:  # .off: Emuendo switched off on Batocera
        if not os.path.isfile(path):
            continue
        try:
            o = json.load(open(path))
            if o.get("ServerIp") == relay_host:
                o["ServerIp"] = new
                json.dump(o, open(path, "w"), indent=2)
        except (OSError, ValueError):
            pass
    for path in [conf.get("hosts_line"), conf.get("hosts_file")]:
        try:
            if path and os.path.isfile(path):
                text = open(path).read()
                if relay_host in text:
                    open(path, "w").write(text.replace(relay_host + " nat.nextendo.network", new + " nat.nextendo.network"))
        except OSError:
            pass
    return new


def is_private(ip):
    try:
        a, b = [int(x) for x in ip.split(".")[:2]]
    except (ValueError, AttributeError):
        return False
    return a == 10 or a == 127 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


class Server:
    def __init__(self, url, ca=None, token=None):
        self.token = token
        self.last_join = 0
        u = urllib.parse.urlparse(url)
        self.https = u.scheme == "https"
        self.host = u.hostname
        self.port = u.port or (443 if self.https else 80)
        self.ctx = None
        if self.https and ca:
            # Emuendo's own certificate, plus the normal ones (the server's short name has a real certificate)
            self.ctx = ssl.create_default_context()
            self.ctx.load_verify_locations(cadata=ca)
        self.conn = None
        self.lock = threading.Lock()

    def _connect(self):
        if self.https:
            return http.client.HTTPSConnection(self.host, self.port, context=self.ctx, timeout=3)
        return http.client.HTTPConnection(self.host, self.port, timeout=3)

    def join(self):
        """Keep this connection's internet address unlocked (same as the invite's option 2)."""
        if not self.token:
            return
        with self.lock:
            try:
                c = self._connect()
                c.request("POST", "/emuendo/join", body=json.dumps({"token": self.token}),
                          headers={"Content-Type": "application/json"})
                r = c.getresponse()
                r.read()
                c.close()
                self.last_join = time.time()
                if r.status != 200:
                    log("The server did not accept the invite (%s) - it may have been cancelled" % r.status)
            except (OSError, http.client.HTTPException) as e:
                log("Could not reach the server: %s" % e)

    def mapping(self):
        if self.token and time.time() - self.last_join > 600:
            self.join()
        with self.lock:
            for _ in range(2):
                try:
                    if self.conn is None:
                        self.conn = self._connect()
                    self.conn.request("GET", "/emuendo/mapping")
                    r = self.conn.getresponse()
                    body = r.read().decode()
                    if r.status == 403 and self.token:
                        self.lock.release()
                        try:
                            self.join()
                        finally:
                            self.lock.acquire()
                        continue
                    return json.loads(body or "{}")
                except (OSError, http.client.HTTPException, ValueError):
                    try:
                        self.conn.close()
                    except Exception:
                        pass
                    self.conn = None
            return {}


# ------------------------------------------------------------------ relay
# Race traffic to other players goes through the Emuendo server: this helper keeps one outgoing
# UDP tunnel to it (routers always let replies to outgoing traffic back in), and gives each other
# player a local port on this machine that the game talks to.
RELAY_PORT = 10100
MAGIC = b"EMR1"


class Relay:
    def __init__(self, host, token):
        self.host = host
        self.tid = hashlib.sha256(b"emuendo-relay:" + token.encode()).digest()[:8]
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", 0))
        self.server = None  # (ip, RELAY_PORT) once resolved: the socket is connected to it, and only
        #                     packets from that address and port are read (see from_server)
        self.game_port = 0
        self.peers = {}  # local port -> (cid, socket)
        self.game_addr = {}  # local port -> where the game sends from on that connection
        self.last_port = {}  # cid -> local port the game used most recently for that player
        self.lock = threading.Lock()
        self.acked = False
        self.rules = {}  # (ip, port) -> local port the rule sends it to
        self.transparent = self.setup_redirect()

    # Transparent mode (Linux, root, iptables): the game keeps the other players' real addresses,
    # and a firewall rule on this machine sends its packets for them into the relay. Replies come
    # back translated by the kernel, so the game sees each player at its real address.
    def ipt(self, *args):
        return subprocess.run(["iptables", "-w", "-t", "nat"] + list(args), capture_output=True).returncode == 0

    def setup_redirect(self):
        if os.environ.get("EMUENDO_NO_REDIRECT") or not hasattr(os, "geteuid") or os.geteuid() != 0 or not shutil.which("iptables"):
            return False
        self.ipt("-N", "EMUENDO")
        if not self.ipt("-F", "EMUENDO"):
            return False
        if not self.ipt("-C", "OUTPUT", "-j", "EMUENDO"):
            if not self.ipt("-I", "OUTPUT", "-j", "EMUENDO"):
                return False
        atexit.register(lambda: self.ipt("-F", "EMUENDO"))
        log("Relay: firewall redirect ready")
        return True

    def redirect(self, cid, ip, port, local):
        key = (ip, port)
        old = self.rules.get(key)
        if old == local:
            return
        if old is not None:
            # Same address, new local port (a new connection): the old rule would keep winning.
            self.ipt("-D", "EMUENDO", "-p", "udp", "-d", ip, "--dport", str(port), "-j", "REDIRECT", "--to-ports", str(old))
            del self.rules[key]
        if len(self.rules) > 300:
            self.ipt("-F", "EMUENDO")
            self.rules.clear()
        if self.ipt("-A", "EMUENDO", "-p", "udp", "-d", ip, "--dport", str(port), "-j", "REDIRECT", "--to-ports", str(local)):
            self.rules[key] = local
            log("Relay: packets for player %d (%s:%d) now go through the relay" % (cid, ip, port))

    def connect_server(self):
        """Resolves the server's address once and connects the socket to it, so the kernel only
        delivers packets from the server's IP and relay port. Until then nothing is read."""
        if self.server:
            return True
        try:
            ip = socket.gethostbyname(self.host)
            self.sock.connect((ip, RELAY_PORT))
        except OSError as e:
            log("Relay: cannot reach %s: %s" % (self.host, e))
            return False
        self.server = (ip, RELAY_PORT)
        return True

    def hello(self):
        pkt = MAGIC + b"\x01" + self.tid + socket.inet_aton(BIND) + struct.pack(">HB", self.game_port, 1 if self.transparent else 0)
        if not self.connect_server():
            return
        try:
            self.sock.send(pkt)
        except OSError as e:
            log("Relay: cannot reach %s: %s" % (self.host, e))

    def set_game_port(self, port):
        if port and port != self.game_port:
            self.game_port = port
            # The game opened a new connection: forget where the old one sent from, so packets
            # for it aren't delivered to a port the game has closed.
            for lp, addr in list(self.game_addr.items()):
                if addr[1] != port:
                    del self.game_addr[lp]
            log("Relay: game is using port %d" % port)
            self.hello()

    def peer_socket(self, cid, port=None):
        with self.lock:
            if port is None:
                port = self.last_port.get(cid) or 30000 + cid % 30000
            got = self.peers.get(port)
            if got:
                return got[1]
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.bind(("127.0.0.1" if self.transparent else BIND, port))
            except OSError as e:
                log("Relay: cannot open local port %d for player %d: %s" % (port, cid, e))
                return None
            self.peers[port] = (cid, s)
            self.last_port.setdefault(cid, port)
        threading.Thread(target=self.from_game, args=(cid, s, port), daemon=True).start()
        log("Relay: player %d is reachable at %s:%d" % (cid, "127.0.0.1" if self.transparent else BIND, port))
        return s

    def from_game(self, cid, s, lport):
        head = MAGIC + b"\x02" + self.tid + struct.pack(">I", cid)
        while True:
            try:
                data, addr = s.recvfrom(4096)
            except OSError:
                return
            self.game_addr[lport] = addr
            self.last_port[cid] = lport
            self.set_game_port(addr[1])
            if not self.server:
                continue
            try:
                self.sock.send(head + data)
            except OSError:
                pass

    def from_server(self):
        while True:
            try:
                data, sender = self.sock.recvfrom(4096)
            except OSError:
                time.sleep(1)
                continue
            # Only the server: anything else could otherwise add firewall rules on this machine
            if sender != self.server:
                continue
            if len(data) < 5 or data[:4] != MAGIC:
                continue
            kind = data[4]
            if kind == 1:
                if not self.acked:
                    log("Relay: connected to the server")
                self.acked = True
            elif kind == 4 and len(data) >= 11:
                cid, port = struct.unpack(">IH", data[5:11])
                if self.peer_socket(cid, port):
                    self.last_port[cid] = port
            elif kind == 5 and len(data) >= 17:
                cid, port = struct.unpack(">IH", data[5:11])
                ip = socket.inet_ntoa(data[11:15]); pport = struct.unpack(">H", data[15:17])[0]
                if self.peer_socket(cid, port):
                    self.last_port[cid] = port  # the newest announcement wins
                    self.redirect(cid, ip, pport, port)
            elif kind == 3 and len(data) >= 11:
                cid, dport = struct.unpack(">IH", data[5:11])
                lport = self.last_port.get(cid)
                s = self.peer_socket(cid, lport)
                # Reply on the connection the game is using for that player, to where it sends
                # from, so the kernel translates it back to the player's real address.
                dest = self.game_addr.get(lport)
                if not dest:
                    if self.transparent:
                        # The game hasn't sent to this player yet, so the kernel can't make the packet
                        # look like it came from the player's real address. Drop it; the other side
                        # repeats its packets, and the next ones arrive properly once ours have gone out.
                        continue
                    dest = (BIND, dport or self.game_port)
                if s and dest[1]:
                    try:
                        s.sendto(data[11:], dest)
                    except OSError:
                        pass

    def keepalive(self):
        while True:
            self.hello()
            time.sleep(15)

    def start(self):
        threading.Thread(target=self.from_server, daemon=True).start()
        threading.Thread(target=self.keepalive, daemon=True).start()
        log("Relay: tunnel to %s UDP %d" % (self.host, RELAY_PORT))


RELAY = None


LOGFILE = None


def log(msg):
    line = "%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        print(line, flush=True)
    except (OSError, ValueError, AttributeError):
        pass  # no console (background service on Windows)
    if LOGFILE:
        try:
            if os.path.exists(LOGFILE) and os.path.getsize(LOGFILE) > 500_000:
                os.replace(LOGFILE, LOGFILE + ".old")
            with open(LOGFILE, "a") as f:
                f.write(line + "\n")
        except OSError:
            pass


def fresh_mapping(server):
    """NAT check 1 sees the game first; wait briefly for its record to be fresh."""
    end = time.time() + 0.8
    m = {}
    while True:
        m = server.mapping()
        if m.get("ok") and m.get("ageMs", 1e9) < 5000:
            return m
        if time.time() >= end:
            return m if m.get("ok") else None
        time.sleep(0.1)


def main():
    import signal
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))  # run cleanup (firewall rules) on service stop
    conf_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local_nat.json")
    token = None
    if len(sys.argv) > 1:
        url = sys.argv[1]
        ca = open(sys.argv[2]).read() if len(sys.argv) > 2 and sys.argv[2] != "-" else None
        token = sys.argv[3] if len(sys.argv) > 3 else None
    elif os.path.isfile(conf_file):
        conf = json.load(open(conf_file))
        url, ca, token = "https://%s" % conf["server"], conf["ca"], conf["token"]
        global LOGFILE
        LOGFILE = conf.get("log")
    else:
        url, ca = "http://192.168.0.221", None
    server = Server(url, ca, token)
    while True:
        server.join()
        first = server.mapping()
        if "ip" in first:
            break
        log("Cannot reach %s yet - retrying in 30 seconds" % url)
        time.sleep(30)
    log("Server reachable; it sees this machine as %s" % first["ip"])
    global RELAY
    relay_host = urllib.parse.urlparse(url).hostname
    if len(sys.argv) <= 1 and os.path.isfile(conf_file):
        relay_host = json.load(open(conf_file)).get("relay") or relay_host
        relay_host = follow_server_address(conf_file, relay_host)
    if token and os.environ.get("EMUENDO_NO_RELAY") is None:
        RELAY = Relay(relay_host, token)
        RELAY.start()

    socks = {}
    for p in PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((BIND, p))
        socks[p] = s
    log("Answering NAT check 2 on %s UDP %s. Leave this running, start the game. Ctrl+C stops." % (BIND, " and ".join(map(str, PORTS))))
    seen = set()

    def loop(port):
        s = socks[port]
        other = PORTS[1] if port == PORTS[0] else PORTS[0]
        while True:
            try:
                msg, (ip, cport) = s.recvfrom(256)
            except OSError:
                continue
            if len(msg) < 16:
                continue
            kind = struct.unpack(">I", msg[:4])[0]
            if RELAY:
                RELAY.set_game_port(cport)
            m = fresh_mapping(server)
            if m:
                rip, rport, how = m["ip"], m["port"], "as NAT check 1 saw it"
            else:
                rip, rport, how = ip, cport, "server had no record, used local"
            out = socks[other] if kind in (2, 3, 102) else s
            reply = struct.pack(">IIII", kind, rport,
                                struct.unpack(">I", socket.inet_aton(rip))[0],
                                struct.unpack(">I", socket.inet_aton(BIND))[0])
            try:
                out.sendto(reply, (ip, cport))
            except OSError as e:
                log("send failed: %s" % e)
            k = (kind, port)
            if k not in seen:
                seen.add(k)
                log("NAT check 2: type %d on port %d -> answered %s:%d (%s)" % (kind, port, rip, rport, how))

    for p in PORTS:
        threading.Thread(target=loop, args=(p,), daemon=True).start()
    try:
        while True:
            time.sleep(600)
            server.join()
    except KeyboardInterrupt:
        log("Stopped.")


if __name__ == "__main__":
    main()
