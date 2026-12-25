"""One worker owns the socket. UI events never cross a reconnection."""

import json
import platform
import queue
import socket
import threading
import time
from urllib.parse import urlsplit

import psutil
from websockets.exceptions import InvalidStatus, WebSocketException
from websockets.sync.client import connect

from . import VERSION
from .cleanup import run_cleanup
from .power import enforce_banned_apps, execute_power, kill_process, list_user_processes
from .screen_share import ScreenStreamer
from .usb_guard import enforce_usb_no_exec, set_usb_write_protect

HEARTBEAT = 5
PATH = "/ws/agent/{pc_id}"


def endpoint(server, pc_id, allow_insecure=False):
    url = urlsplit(server)
    if (
        url.scheme not in ("ws", "wss")
        or not url.hostname
        or url.username is not None
        or url.path not in ("", "/")
        or url.query
        or url.fragment
        or url.port == 0
    ):
        raise ValueError("Sunucu adresi wss://sunucu:port biçiminde olmalı.")
    if (
        url.scheme == "ws"
        and url.hostname not in ("localhost", "127.0.0.1", "::1")
        and not allow_insecure
    ):
        raise ValueError(
            "Yerel test dışında wss:// kullanın veya --allow-insecure ile riski kabul edin."
        )
    return server.rstrip("/") + PATH.format(pc_id=pc_id)


def discover(pc_id, target=("255.255.255.255", 50999), timeout=2):
    # Discovery is unauthenticated. List candidates without sending credentials.
    results = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        request = {"type": "AKSU_DISCOVER", "pc_id": pc_id, "version": VERSION}
        sock.sendto(json.dumps(request).encode(), target)
        deadline = time.monotonic() + timeout
        while (left := deadline - time.monotonic()) > 0:
            sock.settimeout(left)
            try:
                raw, (host, _) = sock.recvfrom(2048)
                reply = json.loads(raw)
            except TimeoutError:
                break
            except (ValueError, RecursionError):
                continue
            if not isinstance(reply, dict) or reply.get("type") != "AKSU_SERVER_HERE":
                continue
            port = reply.get("http_port")
            if (
                reply.get("ws_path") == PATH
                and type(port) is int
                and 1 <= port <= 65535
            ):
                results.add(f"ws://{host}:{port}")
    return sorted(results)


class Client:
    def __init__(self, pc_id, url, token):
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise ValueError(
                "AKSU_AGENT_SECRET boşluksuz, yazdırılabilir ASCII olmalı."
            )
        self._authorization = f"Bearer {token}"
        self.pc_id = pc_id
        self.url = url
        self.events = queue.Queue(maxsize=128)
        self.stopped = threading.Event()
        self.locked = True
        self.usb_write_enabled = False
        self.banned_apps = []
        self._ws_lock = threading.Lock()
        self._streamer = None

    def emit(self, event, data):
        while not self.stopped.is_set():
            try:
                self.events.put((event, data), timeout=0.2)
                break
            except queue.Full:
                continue

    def send(self, ws, payload):
        with self._ws_lock:
            ws.send(json.dumps({**payload, "pc_id": self.pc_id}, ensure_ascii=False))

    def exchange(self, ws):
        self.send(
            ws,
            {
                "type": "register",
                "hostname": socket.gethostname(),
                "os": f"{platform.system()} {platform.release()}",
                "agent_version": VERSION,
            },
        )
        self._streamer = ScreenStreamer(lambda frame: self.send(ws, frame))
        outbox = queue.Queue(maxsize=8)
        synced = False
        deadline = time.monotonic() + 10
        next_beat = time.monotonic() + HEARTBEAT
        try:
            while not self.stopped.is_set():
                now = time.monotonic()
                if not synced and now > deadline:
                    raise TimeoutError
                if synced and now >= next_beat:
                    if not self.locked:
                        enforce_banned_apps(self.banned_apps)
                        enforce_usb_no_exec()
                    self.send(
                        ws,
                        {
                            "type": "heartbeat",
                            "locked": self.locked,
                            "cpu_pct": psutil.cpu_percent(),
                            "ram_pct": psutil.virtual_memory().percent,
                            "usb_write_enabled": self.usb_write_enabled,
                            "processes": [] if self.locked else list_user_processes(),
                        },
                    )
                    next_beat = now + HEARTBEAT
                try:
                    request = outbox.get_nowait()
                except queue.Empty:
                    pass
                else:
                    self.send(ws, request)
                    self.emit("sent", request["type"])
                try:
                    raw = ws.recv(timeout=0.15)
                except TimeoutError:
                    continue
                try:
                    msg = json.loads(raw)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(msg, dict):
                    continue
                kind = msg.get("type")
                if kind == "session_state" and not synced:
                    synced = True
                    self.emit("online", outbox)
                if kind == "session_state":
                    self.banned_apps = msg.get("banned_apps") or []
                    self.usb_write_enabled = bool(msg.get("usb_write_enabled", False))
                    set_usb_write_protect(readonly=not self.usb_write_enabled)
                    self.emit("message", msg)
                elif kind == "usb_write_grant":
                    self.usb_write_enabled = bool(msg.get("enabled", False))
                    set_usb_write_protect(readonly=not self.usb_write_enabled)
                    self.emit("message", msg)
                elif kind == "session_end":
                    self.usb_write_enabled = False
                    set_usb_write_protect(readonly=True)
                    if self._streamer:
                        self._streamer.stop()
                    if msg.get("close_apps") is True:
                        run_cleanup(close_apps=True, clear_folders=[], clear_browsers=False)
                    self.emit("message", msg)
                elif kind in ("request_result", "show_message", "dismiss_tamper"):
                    self.emit("message", msg)
                elif kind == "screen_watch_start":
                    self.emit("message", msg)
                    if self._streamer:
                        self._streamer.start(notice_seconds=int(msg.get("notice_seconds", 3)))
                elif kind == "screen_watch_stop":
                    if self._streamer:
                        self._streamer.stop()
                    self.emit("message", msg)
                elif kind == "cleanup_trigger":
                    ok, text = run_cleanup(
                        close_apps=bool(msg.get("close_apps", True)),
                        clear_folders=msg.get("clear_folders"),
                        clear_browsers=bool(msg.get("clear_browsers", True)),
                    )
                    self.send(ws, {"type": "cmd_result", "cmd_id": msg.get("cmd_id"), "ok": ok, "message": text})
                elif kind == "kill_process":
                    ok, text = kill_process(pid=msg.get("pid"), name=msg.get("name", ""))
                    self.send(ws, {"type": "cmd_result", "cmd_id": msg.get("cmd_id"), "ok": ok, "message": text})
                elif kind == "power_cmd":
                    action = msg.get("action", "")
                    if action == "lock":
                        self.emit("message", {"type": "session_end", "reason": "Nöbetçi oturumu kilitledi."})
                    elif action in ("shutdown", "restart"):
                        ok, text = execute_power(action)
                        self.send(ws, {"type": "cmd_result", "cmd_id": msg.get("cmd_id"), "ok": ok, "message": text})
        finally:
            if self._streamer:
                self._streamer.stop()

    def run(self):
        delay = 1
        while not self.stopped.is_set():
            start = time.monotonic()
            try:
                with connect(
                    self.url,
                    additional_headers={"Authorization": self._authorization},
                    proxy=None,
                    open_timeout=5,
                    close_timeout=1,
                    ping_interval=10,
                    ping_timeout=10,
                    max_size=65536,
                ) as ws:
                    self.exchange(ws)
            except InvalidStatus as exc:
                if exc.response.status_code in (401, 403):
                    self.emit(
                        "denied", "Erişim reddedildi. Bağlantı anahtarını kontrol edin."
                    )
                    return
                self.emit("offline", "Sunucu hazır değil. Yeniden deneniyor…")
            except (OSError, WebSocketException, ValueError):
                self.emit("offline", "Bağlantı kesildi. Yeniden deneniyor…")
            if time.monotonic() - start > 30:
                delay = 1
            if self.stopped.wait(delay):
                break
            delay = min(30, delay * 2)
