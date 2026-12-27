import argparse
import functools
import hashlib
import http.server
import json
import os
import re
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
CERT = os.path.join(ROOT, "certs", "localhost.pem")
DUMP_DIR = os.path.join(ROOT, "dump")
CONFIG_DIR = os.path.join(ROOT, "config")
# Use user-writable path for dns.conf to avoid permission issues
DNS_CONF = os.path.join(tempfile.gettempdir(), "galberik_dns.conf")
DNS_SCRIPT = os.path.join(ROOT, "scripts", "fakedns.py")

ANIKETOS_DIR = os.path.join(ROOT, "artifacts", "aniketoshen-1400")
NEXHEN_ELF = os.path.join(ROOT, "artifacts", "nexhen", "nexHEN-PS5.elf")
KSTUFF_ELF = os.path.join(ROOT, "artifacts", "kstuff", "kstuff-ng-fastrace.elf")
SHADOWMOUNT_ELF = os.path.join(ROOT, "artifacts", "shadowmountplus", "shadowmountplus.elf")
AUTOLOADER_ELF = os.path.join(ROOT, "artifacts", "autoloader", "ps5-hen-loader.elf")
PLDMGR_ELF = os.path.join(ROOT, "artifacts", "payloadmanager", "pldmgr_v0.6.6.elf")
KSTUFF_SETTLE_S = float(os.environ.get("PS5_KSTUFF_SETTLE", "20"))
NEXHEN_GAP_S = float(os.environ.get("PS5_NEXHEN_GAP", "5"))
SHADOWMOUNT_GAP_S = float(os.environ.get("PS5_SHADOWMOUNT_GAP", "5"))
PAYLOADMANAGER_GAP_S = float(os.environ.get("PS5_PAYLOADMANAGER_GAP", "5"))
HEN_STREAMS = []
HEN_PROVIDERS = {
    "aniketos": {
        "label": "AniketosHEN",
        "kstuff": KSTUFF_ELF,
        "daemon": os.path.join(ANIKETOS_DIR, "daemon_1400.elf"),
        "util": os.path.join(ANIKETOS_DIR, "util_1400.elf"),
    },
    "nexhen": {
        "label": "nexHEN",
        "kstuff": KSTUFF_ELF,
        "elf": NEXHEN_ELF,
        "shadowmount": SHADOWMOUNT_ELF,
    },
    "payloadmanager": {
        "label": "kstuff + Payload Manager",
        "kstuff": KSTUFF_ELF,
        "elf": PLDMGR_ELF,
        "shadowmount": SHADOWMOUNT_ELF,
    },
}

HEN_LOCK = threading.RLock()
HEN_STATE = {
    "state": "idle",
    "provider": None,
    "message": "Bereit.",
    "updated": time.time(),
}
HEN_RUNNING = False
PS5_OVERRIDE = os.environ.get("PS5_IP", "")
DEFAULT_REDIRECT_URL = "https://marion909.github.io/PS5-HEN-Launcher/jb/index.html"
REDIRECT_URL = os.environ.get("PS5_REDIRECT_URL", DEFAULT_REDIRECT_URL)
HEN_LEAVE_SILENCE = 2.0
PAGE_LOCK = threading.Lock()
PAGE_PRESENCE = {"ts": 0.0, "armed": False}

# After a cold PS5 boot, SceShellUI needs roughly two minutes before
# AniketosHEN's toolbox injection is safe; injecting earlier can crash the
# console. Track PS5 offline->online transitions with a lightweight ping
# monitor and block HEN pushes during that settle window.
MIN_HEN_UPTIME = 0.0
BOOT_LOCK = threading.Lock()
BOOT_STATE = {
    "known": False,       # true once we observed an offline -> online transition
    "online_since": 0.0,  # wall clock when the PS5 came back online
    "seen_offline": False,
    "fails": 0,
}
PS5_MONITOR_STARTED = False


def ps5_ping_once(ip):
    ping = "/sbin/ping" if os.path.exists("/sbin/ping") else "ping"
    try:
        result = subprocess.run([ping, "-c", "1", "-W", "1200", ip],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                timeout=2.0)
        return result.returncode == 0
    except Exception:
        return False


def ps5_boot_monitor(ip):
    while True:
        ok = ps5_ping_once(ip)
        now = time.time()
        with BOOT_LOCK:
            if ok:
                if BOOT_STATE["seen_offline"]:
                    BOOT_STATE["online_since"] = now
                    BOOT_STATE["known"] = True
                    BOOT_STATE["seen_offline"] = False
                    BOOT_STATE["fails"] = 0
                    print("[HEN] PS5 %s wieder online — Boot-Settle-Fenster gestartet" % ip, flush=True)
                else:
                    BOOT_STATE["fails"] = 0
            else:
                BOOT_STATE["fails"] += 1
                if BOOT_STATE["fails"] >= 2 and not BOOT_STATE["seen_offline"]:
                    BOOT_STATE["seen_offline"] = True
                    print("[HEN] PS5 %s offline (Neustart?)" % ip, flush=True)
        time.sleep(2.5)


def start_ps5_monitor(ip):
    global PS5_MONITOR_STARTED
    if not ip or PS5_MONITOR_STARTED:
        return
    PS5_MONITOR_STARTED = True
    threading.Thread(target=ps5_boot_monitor, args=(ip,),
                     name="ps5-boot-monitor", daemon=True).start()


def hen_boot_block_seconds():
    """Return remaining settle seconds if the PS5 just rebooted, else 0."""
    with BOOT_LOCK:
        if not BOOT_STATE["known"]:
            return 0.0
        age = time.time() - BOOT_STATE["online_since"]
        remaining = MIN_HEN_UPTIME - age
        return remaining if remaining > 0 else 0.0


def hen_set(state, message, provider=None):
    with HEN_LOCK:
        HEN_STATE["state"] = state
        HEN_STATE["message"] = message
        if provider is not None:
            HEN_STATE["provider"] = provider
        HEN_STATE["updated"] = time.time()
    print("[HEN] %s: %s" % (state, message), flush=True)


def hen_snapshot():
    with HEN_LOCK:
        snap = dict(HEN_STATE)
        snap["running"] = HEN_RUNNING
        return snap


def port_open(host, port, timeout=0.5):
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        return True
    except OSError:
        return False


class HenStreamer:
    """Persistent TCP 9021 payload push with stdout/stderr line streaming."""

    def __init__(self, ip, path, label, markers):
        self.ip = ip
        self.path = path
        self.label = label
        self.markers = markers
        self.sock = None
        self.closed = threading.Event()
        self.thread = None
        self.buf = b""

    def start(self):
        with open(self.path, "rb") as fp:
            data = fp.read()
        self.sock = socket.create_connection((self.ip, 9021), timeout=10.0)
        self.sock.settimeout(180.0)
        print("[HEN] sending %s (%d bytes, sha256 %s) to %s:9021" % (
            os.path.basename(self.path), len(data),
            hashlib.sha256(data).hexdigest()[:16], self.ip), flush=True)
        t0 = time.time()
        self.sock.sendall(data)
        print("[HEN] SENT %s %d bytes in %.2f s" % (
            self.label, len(data), time.time() - t0), flush=True)
        try:
            self.sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        self.thread = threading.Thread(target=self._reader,
                                       name="hen-recv-" + self.label,
                                       daemon=True)
        self.thread.start()

    def _on_line(self, line):
        print("[HEN][%s] %s" % (self.label, line), flush=True)
        for needle, ev in self.markers.items():
            if needle in line:
                ev.set()

    def _reader(self):
        try:
            self.sock.settimeout(1.0)
            while not self.closed.is_set():
                try:
                    chunk = self.sock.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                self.buf += chunk
                while b"\n" in self.buf:
                    raw, self.buf = self.buf.split(b"\n", 1)
                    line = raw.decode("utf-8", "replace").rstrip("\r")
                    if line:
                        self._on_line(line)
            if self.buf.strip() and not self.closed.is_set():
                self._on_line(self.buf.decode("utf-8", "replace").strip())
        finally:
            self.closed.set()

    def close(self):
        self.closed.set()
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass


def hen_wait_event(ev, timeout, streamer):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if ev.wait(0.2):
            return True
        if streamer.closed.is_set():
            return ev.wait(0.3)
    return False


def hen_send_shadowmount(ip, provider):
    shadow = SHADOWMOUNT_ELF
    if not os.path.isfile(shadow):
        hen_set("failed", "shadowmountplus.elf fehlt im artifacts-Ordner.", provider)
        return False
    hen_set("sending", "Sende ShadowMountPlus 1.17beta13b ...", provider)
    mstream = HenStreamer(ip, shadow, "shadowmountplus", {})
    try:
        mstream.start()
    except OSError as exc:
        hen_set("failed", "ShadowMountPlus-Push fehlgeschlagen: %s" % exc, provider)
        return False
    HEN_STREAMS.append(mstream)
    time.sleep(2.0)
    if mstream.closed.is_set():
        hen_set("stalled", "ShadowMountPlus wurde beendet/abgelehnt. Bitte PS5 prüfen und neu versuchen.", provider)
        return False
    return True


def hen_install_autoloader(ip, provider):
    """Install/update the offline PS5 HEN Loader homescreen app after HEN is up.

    The installer writes the autoloader + HEN payloads to /data, caches the
    offline page via AppCache and installs the HENA00001 homescreen app. The
    HEN chain is already live at this point; an installer failure is logged but
    does not undo the working HEN session.
    """
    if not os.path.isfile(AUTOLOADER_ELF):
        print("[HEN] autoloader installer missing: %s" % AUTOLOADER_ELF, flush=True)
        return False
    hen_set("booting", "HEN bereit — installiere PS5 HEN Loader (Autoloader) auf der PS5 ...", provider)
    done = threading.Event()
    stream = HenStreamer(ip, AUTOLOADER_ELF, "autoloader", {
        "App installed": done,
        "App Ready": done,
        "cached successfully": done,
    })
    try:
        stream.start()
    except OSError as exc:
        print("[HEN] autoloader push failed: %s" % exc, flush=True)
        return False
    HEN_STREAMS.append(stream)
    got = hen_wait_event(done, 90, stream)
    if not got:
        print("[HEN] autoloader install marker timeout — continuing anyway", flush=True)
    # Let the installer finish writing/caching and exit cleanly.
    deadline = time.time() + 20
    while time.time() < deadline and not stream.closed.is_set():
        time.sleep(0.2)
    if stream.closed.is_set():
        stream.close()
    print("[HEN] autoloader install %s (marker=%s)" % ("finished" if got else "uncertain", got), flush=True)
    return got


def hen_push_aniketos(ip):
    daemon_path = HEN_PROVIDERS["aniketos"]["daemon"]
    util_path = HEN_PROVIDERS["aniketos"]["util"]
    if not os.path.isfile(daemon_path) or not os.path.isfile(util_path):
        hen_set("failed", "AniketosHEN-Dateien fehlen im artifacts-Ordner.", "aniketos")
        return
    if any(port_open(ip, p, 0.25) for p in (3232, 8080, 2323)):
        hen_set("failed", "nexHEN läuft noch auf der PS5. Bitte PS5 neu starten und danach AniketosHEN laden (nicht über ein laufendes nexHEN laden).", "aniketos")
        return
    if port_open(ip, 9048, 0.4):
        if port_open(ip, 5055, 0.4):
            hen_set("live", "AniketosHEN läuft bereits (Ports 9048 + 5055 offen).", "aniketos")
        else:
            hen_set("failed", "AniketosHEN-Daemon läuft bereits, aber util ist nicht aktiv. Bitte PS5 neu starten und HEN frisch laden.", "aniketos")
        return
    hen_set("waiting", "Warte auf socksrv auf Port 9021 ...", "aniketos")
    deadline = time.time() + 30
    while time.time() < deadline and not port_open(ip, 9021, 0.5):
        time.sleep(0.3)
    if not port_open(ip, 9021, 1.0):
        hen_set("failed", "TCP 9021 ist nicht offen — bitte Exploit erneut versuchen.", "aniketos")
        return
    if not os.path.isfile(KSTUFF_ELF):
        hen_set("failed", "kstuff-ELF fehlt im artifacts-Ordner.", "aniketos")
        return
    # 1) kstuff-ng as the first payload, then AniketosHEN.
    hen_set("sending", "Sende kstuff-ng als ersten Payload ...", "aniketos")
    kstuff = HenStreamer(ip, KSTUFF_ELF, "kstuff", {})
    try:
        kstuff.start()
    except OSError as exc:
        hen_set("failed", "kstuff-Push fehlgeschlagen: %s" % exc, "aniketos")
        return
    HEN_STREAMS.append(kstuff)
    print("[HEN] kstuff sent; waiting %.1fs settle before AniketosHEN" % KSTUFF_SETTLE_S, flush=True)
    hen_set("booting", "kstuff-ng geladen — warte %.0fs, dann folgt AniketosHEN ..." % KSTUFF_SETTLE_S, "aniketos")
    deadline = time.time() + KSTUFF_SETTLE_S
    while time.time() < deadline and not kstuff.closed.is_set():
        time.sleep(0.2)
    if kstuff.closed.is_set():
        hen_set("failed", "kstuff wurde vorzeitig beendet (ELF-Loader-Verbindung geschlossen). AniketosHEN nicht gesendet — PS5 neu starten und erneut versuchen.", "aniketos")
        return
    hen_set("sending", "kstuff aktiv — sende AniketosHEN daemon ...", "aniketos")
    toolbox = threading.Event()
    daemon = HenStreamer(ip, daemon_path, "daemon", {
        "Toolbox online": toolbox,
        "welcome to AniketosHEN": toolbox,
    })
    try:
        daemon.start()
    except OSError as exc:
        hen_set("failed", "daemon-Push fehlgeschlagen: %s" % exc, "aniketos")
        return
    try:
        # The daemon injects into SceShellUI only while the Home screen is
        # active. Leaving User's Guide open here makes the injection fail and
        # can crash ShellUI, so tell the user to back out immediately.
        hen_set("booting", "AniketosHEN startet — Toolbox wird injiziert. Du kannst mit CIRCLE / PS → Home zur Home-Zentrale zurückgehen und dort bleiben, bis die Toolbox erscheint.", "aniketos")
        got = hen_wait_event(toolbox, 120, daemon)
        if not got:
            # Never send util unless the daemon actually reported Toolbox online.
            # Sending it after a failed ShellUI injection can crash the console.
            hen_set("stalled", "Daemon gesendet, aber Toolbox nicht online (ShellUI-Injection fehlgeschlagen). Bitte PS5 neu starten und erneut versuchen.", "aniketos")
            return
        hen_set("booting", "Toolbox online — starte util ...", "aniketos")
        time.sleep(2.0)
        attached = threading.Event()
        util = HenStreamer(ip, util_path, "util", {
            "starting AniketosHEN Utilities": attached,
            "[remote] ShellUI attached": attached,
        })
        try:
            util.start()
        except OSError as exc:
            hen_set("failed", "util-Push fehlgeschlagen: %s" % exc, "aniketos")
            return
        hen_wait_event(attached, 60, util)
        ok = port_open(ip, 9048, 1.0) or attached.is_set()
        if ok:
            hen_set("booting", "AniketosHEN bereit — warte %.0fs, dann ShadowMountPlus ..." % SHADOWMOUNT_GAP_S, "aniketos")
            time.sleep(SHADOWMOUNT_GAP_S)
            if hen_send_shadowmount(ip, "aniketos"):
                hen_install_autoloader(ip, "aniketos")
                hen_set("live", "AniketosHEN + ShadowMountPlus sind geladen — PS5 HEN Loader ist installiert. Viel Spaß!", "aniketos")
        else:
            hen_set("stalled", "util gesendet, aber ShellUI noch nicht attached. Erneut versuchen?", "aniketos")
    finally:
        daemon.close()


def hen_push_nexhen(ip):
    elf = HEN_PROVIDERS["nexhen"]["elf"]
    shadow = HEN_PROVIDERS["nexhen"]["shadowmount"]
    if not os.path.isfile(elf):
        hen_set("failed", "nexHEN-PS5.elf fehlt im artifacts-Ordner.", "nexhen")
        return
    if not os.path.isfile(shadow):
        hen_set("failed", "shadowmountplus.elf fehlt im artifacts-Ordner.", "nexhen")
        return
    if not os.path.isfile(KSTUFF_ELF):
        hen_set("failed", "kstuff-ELF fehlt im artifacts-Ordner.", "nexhen")
        return
    if port_open(ip, 9048, 0.4) or port_open(ip, 5055, 0.4):
        hen_set("failed", "AniketosHEN läuft noch auf der PS5. Bitte PS5 neu starten, bevor du nexHEN lädst.", "nexhen")
        return
    if any(port_open(ip, p, 0.25) for p in (3232, 8080, 2323)):
        hen_set("live", "nexHEN läuft bereits.", "nexhen")
        return
    hen_set("waiting", "Warte auf socksrv auf Port 9021 ...", "nexhen")
    deadline = time.time() + 30
    while time.time() < deadline and not port_open(ip, 9021, 0.5):
        time.sleep(0.3)
    if not port_open(ip, 9021, 1.0):
        hen_set("failed", "TCP 9021 ist nicht offen — bitte Exploit erneut versuchen.", "nexhen")
        return

    # 1) kstuff-ng-fastrace first, keep the stream open and wait 20 s.
    hen_set("sending", "Sende kstuff-ng-fastrace als ersten Payload ...", "nexhen")
    kstream = HenStreamer(ip, KSTUFF_ELF, "kstuff", {})
    try:
        kstream.start()
    except OSError as exc:
        hen_set("failed", "kstuff-Push fehlgeschlagen: %s" % exc, "nexhen")
        return
    HEN_STREAMS.append(kstream)
    print("[HEN] kstuff sent; waiting %.1fs before nexHEN" % KSTUFF_SETTLE_S, flush=True)
    hen_set("booting", "kstuff-ng-fastrace geladen — warte %.0fs, dann nexHEN ..." % KSTUFF_SETTLE_S, "nexhen")
    deadline = time.time() + KSTUFF_SETTLE_S
    while time.time() < deadline and not kstream.closed.is_set():
        time.sleep(0.2)
    if kstream.closed.is_set():
        hen_set("failed", "kstuff wurde vorzeitig beendet (ELF-Loader-Verbindung geschlossen). nexHEN nicht gesendet — PS5 neu starten und erneut versuchen.", "nexhen")
        return

    # 2) nexHEN v1.50
    hen_set("sending", "Sende nexHEN v1.50 ...", "nexhen")
    nstream = HenStreamer(ip, elf, "nexhen", {"nexHEN": threading.Event(), "unpacked bytes": threading.Event(), "handed to the loader": threading.Event()})
    try:
        nstream.start()
    except OSError as exc:
        hen_set("failed", "nexHEN-Push fehlgeschlagen: %s" % exc, "nexhen")
        return
    HEN_STREAMS.append(nstream)
    print("[HEN] nexHEN sent; waiting %.1fs before ShadowMountPlus" % NEXHEN_GAP_S, flush=True)
    hen_set("booting", "nexHEN geladen — warte %.0fs, dann ShadowMountPlus ..." % NEXHEN_GAP_S, "nexhen")
    time.sleep(NEXHEN_GAP_S)

    # 3) ShadowMountPlus
    if hen_send_shadowmount(ip, "nexhen"):
        hen_install_autoloader(ip, "nexhen")
        hen_set("live", "nexHEN + ShadowMountPlus sind geladen — PS5 HEN Loader ist installiert. Viel Spaß!", "nexhen")

def hen_push_payloadmanager(ip):
    """kstuff-ng-fastrace -> 20 s -> Payload Manager v0.6.6 -> 5 s -> ShadowMountPlus.

    No HEN is loaded: Payload Manager v0.6.6 runs instead and serves its web UI
    on port 8084; ShadowMountPlus still mounts image apps via kstuff.
    """
    elf = HEN_PROVIDERS["payloadmanager"]["elf"]
    if not os.path.isfile(elf):
        hen_set("failed", "pldmgr_v0.6.6.elf fehlt im artifacts-Ordner.", "payloadmanager")
        return
    if any(port_open(ip, p, 0.25) for p in (3232, 8080, 2323)):
        hen_set("failed", "nexHEN läuft noch auf der PS5. Bitte PS5 neu starten, bevor du kstuff + Payload Manager lädst.", "payloadmanager")
        return
    if port_open(ip, 9048, 0.4) or port_open(ip, 5055, 0.4):
        hen_set("failed", "AniketosHEN läuft noch auf der PS5. Bitte PS5 neu starten, bevor du kstuff + Payload Manager lädst.", "payloadmanager")
        return
    if not os.path.isfile(KSTUFF_ELF) or not os.path.isfile(SHADOWMOUNT_ELF):
        hen_set("failed", "kstuff- oder ShadowMountPlus-ELF fehlt im artifacts-Ordner.", "payloadmanager")
        return
    hen_set("waiting", "Warte auf socksrv auf Port 9021 ...", "payloadmanager")
    deadline = time.time() + 30
    while time.time() < deadline and not port_open(ip, 9021, 0.5):
        time.sleep(0.3)
    if not port_open(ip, 9021, 1.0):
        hen_set("failed", "TCP 9021 ist nicht offen — bitte Exploit erneut versuchen.", "payloadmanager")
        return

    # 1) kstuff-ng-fastrace first, keep the stream open and wait 20 s.
    hen_set("sending", "Sende kstuff-ng-fastrace als ersten Payload ...", "payloadmanager")
    kstream = HenStreamer(ip, KSTUFF_ELF, "kstuff", {})
    try:
        kstream.start()
    except OSError as exc:
        hen_set("failed", "kstuff-Push fehlgeschlagen: %s" % exc, "payloadmanager")
        return
    HEN_STREAMS.append(kstream)
    print("[HEN] kstuff sent; waiting %.1fs before Payload Manager" % KSTUFF_SETTLE_S, flush=True)
    hen_set("booting", "kstuff-ng-fastrace geladen — warte %.0fs, dann Payload Manager ..." % KSTUFF_SETTLE_S, "payloadmanager")
    deadline = time.time() + KSTUFF_SETTLE_S
    while time.time() < deadline and not kstream.closed.is_set():
        time.sleep(0.2)
    if kstream.closed.is_set():
        hen_set("failed", "kstuff wurde vorzeitig beendet (ELF-Loader-Verbindung geschlossen). Payload Manager nicht gesendet — PS5 neu starten und erneut versuchen.", "payloadmanager")
        return

    # 2) Payload Manager v0.6.6
    hen_set("sending", "Sende Payload Manager v0.6.6 ...", "payloadmanager")
    pstream = HenStreamer(ip, elf, "payloadmanager", {"Payload Manager": threading.Event()})
    try:
        pstream.start()
    except OSError as exc:
        hen_set("failed", "Payload-Manager-Push fehlgeschlagen: %s" % exc, "payloadmanager")
        return
    HEN_STREAMS.append(pstream)
    print("[HEN] Payload Manager sent; waiting %.1fs before ShadowMountPlus" % PAYLOADMANAGER_GAP_S, flush=True)
    hen_set("booting", "Payload Manager geladen — warte %.0fs, dann ShadowMountPlus ..." % PAYLOADMANAGER_GAP_S, "payloadmanager")
    time.sleep(PAYLOADMANAGER_GAP_S)

    # 3) ShadowMountPlus + automatic PS5 HEN Loader install
    if hen_send_shadowmount(ip, "payloadmanager"):
        hen_install_autoloader(ip, "payloadmanager")
        hen_set("live", "kstuff + Payload Manager + ShadowMountPlus sind geladen — PS5 HEN Loader ist installiert. Viel Spaß!", "payloadmanager")


def hen_page_here():
    with PAGE_LOCK:
        PAGE_PRESENCE["ts"] = time.time()


def start_hen_load(provider, ip, force=False, wait_leave=False):
    global HEN_RUNNING
    if provider not in HEN_PROVIDERS:
        hen_set("failed", "Unbekannter HEN-Anbieter: %s" % provider)
        return
    remaining = hen_boot_block_seconds()
    if remaining > 0:
        wait_s = int(remaining) + 1
        hen_set("failed", "PS5 ist gerade erst gebootet. Bitte noch %d s warten (SceShellUI braucht ca. 3 Minuten), dann AniketosHEN erneut laden — sonst droht ein Crash." % wait_s, provider)
        return
    with HEN_LOCK:
        if HEN_RUNNING:
            print("[HEN] push already running; ignoring %s request" % provider, flush=True)
            return
        HEN_RUNNING = True
        HEN_STATE["state"] = "waiting"
        HEN_STATE["provider"] = provider
        HEN_STATE["message"] = (
            "Jetzt mit CIRCLE / PS → Home zurückgehen — HEN startet automatisch, sobald der Guide verlassen ist." if wait_leave
            else "HEN-Anforderung erhalten ..."
        )
        HEN_STATE["updated"] = time.time()
    if wait_leave:
        with PAGE_LOCK:
            PAGE_PRESENCE["armed"] = True
            PAGE_PRESENCE["ts"] = time.time()
    target = PS5_OVERRIDE or ip
    print("[HEN] request provider=%s ip=%s force=%s wait_leave=%s" % (
        provider, target, force, wait_leave), flush=True)

    def worker():
        global HEN_RUNNING
        try:
            if wait_leave:
                deadline = time.time() + 180
                while time.time() < deadline:
                    with PAGE_LOCK:
                        last = PAGE_PRESENCE["ts"]
                    if time.time() - last >= HEN_LEAVE_SILENCE:
                        break
                    time.sleep(0.1)
                with PAGE_LOCK:
                    PAGE_PRESENCE["armed"] = False
                if time.time() >= deadline:
                    hen_set("failed", "User's Guide wurde nicht verlassen — bitte nach dem Klick mit CIRCLE / PS → Home zurückgehen.", provider)
                    return
                print("[HEN] User's Guide left — starting %s push" % provider, flush=True)
                hen_set("waiting", "User's Guide verlassen — starte %s ..." % HEN_PROVIDERS[provider]["label"], provider)
            if provider == "aniketos":
                hen_push_aniketos(target)
            elif provider == "nexhen":
                hen_push_nexhen(target)
            elif provider == "payloadmanager":
                hen_push_payloadmanager(target)
        except Exception as exc:
            hen_set("failed", "HEN-Load Fehler: %s" % exc, provider)
        finally:
            with HEN_LOCK:
                HEN_RUNNING = False

    threading.Thread(target=worker, name="hen-load-" + provider, daemon=True).start()


class RequestHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def log_request(self, code="-", size="-"):
        if not self.path.startswith("/beacon/"):
            print("[LOG] %s %s %s" % (self.command, self.path, code), flush=True)

    def log_error(self, fmt, *args):
        print("[LOG][ERR] " + (fmt % args), flush=True)

    def replace_locale(self):
        self.path = re.sub(r"^\/document\/(\w{2})\/ps5", "/document/en/ps5", self.path)

    def do_GET(self):
        path_only = self.path.split("?", 1)[0]
        if path_only == "/hen/status":
            body = json.dumps(hen_snapshot()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return None
        if REDIRECT_URL and (path_only == "/" or path_only == "/index.html" or path_only.startswith("/document/")):
            self.send_response(302)
            self.send_header("Location", REDIRECT_URL)
            self.send_header("Content-Length", "0")
            self.end_headers()
            print("[LOG] redirect %s -> %s" % (self.path, REDIRECT_URL), flush=True)
            return None
        if self.path.startswith("/document/en/ps5/index.html") and "frame=1" in self.path:
            self.path = "/document/en/ps5/frame_probe.html"
        self.replace_locale()
        if self.path.startswith("/docs/") or self.path.startswith("/tools/"):
            self.send_error(404)
            return None
        return super().do_GET()

    def do_POST(self):
        self.replace_locale()
        if self.path.startswith("/beacon/"):
            return self.beacon()

        tn = self.path.lstrip("/document/en/ps5/")
        print("!POST!: tn:\n" + tn)
        fn = tn
        if not tn.startswith("T_"):
            if fn != "a.bin":
                print("!POST!: INFO: " + str(self.rfile.read(int(self.headers["Content-length"]))), "utf-8")
                return
            fn = time.strftime("%Y%m%d-%H%M%S") + ".bin"

        os.makedirs(DUMP_DIR, exist_ok=True)
        out_path = os.path.join(DUMP_DIR, os.path.basename(fn))
        print("!POST!: " + self.path + " -->> " + out_path)
        print("test: %d" % int(self.headers["Content-length"]))
        data = self.rfile.read(int(self.headers["Content-length"]))
        with open(out_path, "wb") as f:
            f.write(data)

        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()

    def beacon(self):
        tag = self.path[len("/beacon/"):]
        data = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8", "replace")
        print("[LOG] beacon %s %s" % (tag, data), flush=True)
        self.send_response(204)
        self.end_headers()
        if tag == "HEN_ARM":
            fields = dict(re.findall(r"([A-Za-z0-9_]+)=([^&|]*)", data))
            provider = fields.get("hen") or fields.get("provider") or "aniketos"
            start_hen_load(provider, self.client_address[0], force=True, wait_leave=True)
        elif tag == "HEN_HERE":
            hen_page_here()
        elif tag == "HEN_LOAD":
            fields = dict(re.findall(r"([A-Za-z0-9_]+)=([^&|]*)", data))
            provider = fields.get("hen") or fields.get("provider") or "aniketos"
            force = fields.get("force") == "1"
            start_hen_load(provider, self.client_address[0], force=force)


def stop(signum, frame):
    raise KeyboardInterrupt


def local_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("1.1.1.1", 80))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def ensure_cert():
    if os.path.isfile(CERT):
        return True

    os.makedirs(os.path.dirname(CERT), exist_ok=True)
    key = os.path.join(ROOT, "certs", "key.pem")
    crt = os.path.join(ROOT, "certs", "cert.pem")
    result = subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            key,
            "-out",
            crt,
            "-days",
            "3650",
            "-subj",
            "/CN=manuals.playstation.net",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        print("[LOG][ERR] failed to generate " + CERT, flush=True)
        return False

    with open(crt, "rb") as cert_file, open(key, "rb") as key_file:
        data = cert_file.read() + key_file.read()
    with open(CERT, "wb") as out:
        out.write(data)
    os.remove(key)
    os.remove(crt)
    print("[LOG] generated self-signed certificate: " + CERT, flush=True)
    return True


def start_dns(ip, port):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(DNS_CONF, "w") as f:
        f.write("A manuals.playstation.net %s\n" % ip)

    process = subprocess.Popen(
        [sys.executable, "-u", DNS_SCRIPT, "-c", DNS_CONF, "-p", str(port)],
    )
    time.sleep(1)
    if process.poll() is not None:
        return None
    return process


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=os.environ.get("PS5_HOST_PORT", "443"))
    parser.add_argument("--dns-port", default=os.environ.get("PS5_DNS_PORT", "53"))
    parser.add_argument("--ip", default=os.environ.get("PS5_IP", ""))
    parser.add_argument("--ps5", default=os.environ.get("PS5_IP", ""),
                        help="PS5 IP for HEN push (default: IP of the PS5 that loaded the page)")
    parser.add_argument("--no-dns", action="store_true")
    parser.add_argument("--redirect-url", default=os.environ.get("PS5_REDIRECT_URL", DEFAULT_REDIRECT_URL),
                        help="302 redirect for User's Guide requests (default: GitHub Pages page; empty string to serve local files)")
    args = parser.parse_args()

    global PS5_OVERRIDE, REDIRECT_URL
    PS5_OVERRIDE = args.ps5 or PS5_OVERRIDE
    REDIRECT_URL = args.redirect_url
    start_ps5_monitor(PS5_OVERRIDE)
    # We may have started while the PS5 was already back from a reboot; be
    # conservative and assume the boot settle window starts with host start.
    with BOOT_LOCK:
        if not BOOT_STATE["known"]:
            BOOT_STATE["known"] = True
            BOOT_STATE["online_since"] = time.time()
            print("[HEN] initial boot-settle window: %d s" % int(MIN_HEN_UPTIME), flush=True)

    try:
        port = int(args.port)
        dns_port = int(args.dns_port)
    except ValueError:
        print("[LOG][ERR] invalid port", flush=True)
        return 1

    ip = args.ip or local_ip()
    if not ip:
        print("[LOG][ERR] cannot detect local IP, use --ip", flush=True)
        return 1

    if not ensure_cert():
        return 1

    dns_process = None
    if not args.no_dns:
        dns_process = start_dns(ip, dns_port)
        if dns_process is None:
            print("[LOG][ERR] dns failed on port %d" % dns_port, flush=True)
            return 1

    os.makedirs(DUMP_DIR, exist_ok=True)

    handler = functools.partial(RequestHandler, directory=ROOT)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=CERT)
    try:
        httpd = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
        httpd.daemon_threads = True
    except OSError as error:
        print("[LOG][ERR] cannot bind port %d: %s" % (port, error), flush=True)
        if dns_process is not None:
            dns_process.terminate()
        return 1

    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    signal.signal(signal.SIGTERM, stop)
    print("[LOG] serving[%s]:%d" % (ip, port), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        if dns_process is not None:
            dns_process.terminate()
            try:
                dns_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                dns_process.kill()
            print("[LOG] dns stopped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
