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

HEARTBEAT = 5
PATH = "/ws/agent/{pc_id}"


def current_request(request, status, session_id):
    """The socket may already have received a newer snapshot than the UI."""
    if request.get("type") == "session_request":
        return status == "locked"
    return (
        request.get("type") in ("extend_request", "usb_write_request")
        and status == "active"
        and type(session_id) is int
        and session_id > 0
        and request.get("session_id") == session_id
    )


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

    def emit(self, event, data):
        while not self.stopped.is_set():
            try:
                self.events.put((event, data), timeout=0.2)
                break
            except queue.Full:
                continue

    def send(self, ws, payload):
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
        outbox = queue.Queue(maxsize=4)
        status, session_id = None, None
        synced = False
        deadline = time.monotonic() + 10
        next_beat = time.monotonic() + HEARTBEAT
        while not self.stopped.is_set():
            now = time.monotonic()
            if not synced and now > deadline:
                raise TimeoutError
            if synced and now >= next_beat:
                self.send(
                    ws,
                    {
                        "type": "heartbeat",
                        "locked": self.locked,
                        "cpu_pct": psutil.cpu_percent(),
                        "ram_pct": psutil.virtual_memory().percent,
                    },
                )
                next_beat = now + HEARTBEAT
            try:
                request = outbox.get_nowait()
            except queue.Empty:
                pass
            else:
                if current_request(request, status, session_id):
                    self.send(ws, request)
                    self.emit("sent", request["type"])
                else:
                    self.emit(
                        "message",
                        {
                            "type": "request_result",
                            "request_type": request["type"],
                            "request_id": request.get("request_id"),
                            "decision": "dismissed",
                            "reason": "Oturum değişti. Talep gönderilmedi.",
                        },
                    )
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
            if kind == "session_state":
                status, session_id = msg.get("status"), msg.get("session_id")
                if not synced:
                    synced = True
                    self.emit("online", outbox)
            elif kind == "session_end" or (
                kind == "power_cmd" and msg.get("action") == "lock"
            ):
                status, session_id = "locked", None
            if kind in (
                "session_state",
                "request_result",
                "session_end",
                "usb_write_grant",
                "show_message",
            ):
                self.emit("message", msg)
            elif kind == "power_cmd" and msg.get("action") == "lock":
                self.emit(
                    "message",
                    {"type": "session_end", "reason": "Nöbetçi oturumu kilitledi."},
                )
            elif kind in (
                "cleanup_trigger",
                "power_cmd",
                "kill_process",
                "screen_watch_start",
            ):
                self.send(
                    ws,
                    {
                        "type": "cmd_result",
                        "cmd_id": msg.get("cmd_id"),
                        "ok": False,
                        "message": f"{kind} bu istemcide desteklenmiyor.",
                    },
                )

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
