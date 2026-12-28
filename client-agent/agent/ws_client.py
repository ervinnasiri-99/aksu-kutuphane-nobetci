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
from .hardening import set_synced_pin_hash
from .power import enforce_banned_apps, execute_power, kill_process, list_user_processes
from .profile_vault import http_base_from_ws, sync_down, sync_up_and_wipe
from .screen_share import ScreenStreamer
from .tamper_detector import TamperDetector
from .usb_guard import set_usb_write_protect
from .wifi_guard import disconnect_wifi, get_connected_wifi, is_ssid_allowed, list_visible_wifis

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
    def __init__(self, pc_id, url, token, initial_tamper=""):
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise ValueError(
                "AKSU_AGENT_SECRET boşluksuz, yazdırılabilir ASCII olmalı."
            )
        self._authorization = f"Bearer {token}"
        self._token = token
        self._http_base = http_base_from_ws(url)
        self._active_session_id = None
        self._vault_enabled = False
        self.pc_id = pc_id
        self.url = url
        self.events = queue.Queue(maxsize=128)
        self.stopped = threading.Event()
        self.locked = True
        self.usb_write_enabled = False
        self.banned_apps = []
        self.tamper_exempt_tools = []
        self.allowed_wifis = ["FATIH", "f@tih", "MEB"]
        self.session_approved_wifis = set()
        self._last_wifi_alert = {}
        self._beat_count = 0
        self._cached_wifis = []
        self._cached_wifi_conn = None
        self._cached_procs = []
        self._pending_tamper = str(initial_tamper or "").strip()
        self._detector = TamperDetector()
        self._ws_lock = threading.Lock()
        self._streamer = None
        self._telemetry_thread = threading.Thread(target=self._telemetry_loop, daemon=True)
        self._telemetry_thread.start()

    def _telemetry_loop(self):
        tick = 0
        while not self.stopped.is_set():
            tick += 1
            try:
                self._cached_procs = list_user_processes()
            except Exception:
                pass
            try:
                self._cached_wifi_conn = get_connected_wifi()
            except Exception:
                self._cached_wifi_conn = None
            if tick % 3 == 1:
                try:
                    self._cached_wifis = list_visible_wifis()
                except Exception:
                    pass
            if self.stopped.wait(4.0):
                break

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
        if self._pending_tamper:
            ev = self._pending_tamper
            self._pending_tamper = ""
            self.send(
                ws,
                {
                    "type": "tamper_alert",
                    "severity": "critical",
                    "event": ev,
                    "detail": "Kiosk süreci zorla kapatıldı ve Watchdog tarafından yeniden başlatıldı.",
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
                    self._beat_count += 1
                    tamper_hit = self._detector.run_all(
                        locked=self.locked,
                        usb_write_enabled=self.usb_write_enabled,
                        banned_apps=self.banned_apps,
                        exempt_tools=self.tamper_exempt_tools,
                    )
                    if tamper_hit:
                        self.send(ws, tamper_hit)
                        self.emit("message", tamper_hit)
                    hw_hit = self._detector.check_hardware_unplug()
                    if hw_hit:
                        self.send(ws, hw_hit)
                    wifi_conn = self._cached_wifi_conn
                    wifi_ssid = wifi_conn["ssid"] if wifi_conn else ""
                    if wifi_ssid and not is_ssid_allowed(wifi_ssid, self.allowed_wifis, self.session_approved_wifis):
                        disconnect_wifi()
                        last_ts = self._last_wifi_alert.get(wifi_ssid.lower(), 0)
                        if now - last_ts >= 30:
                            self._last_wifi_alert[wifi_ssid.lower()] = now
                            self.send(
                                ws,
                                {
                                    "type": "wifi_request",
                                    "ssid": wifi_ssid,
                                    "bssid": wifi_conn.get("bssid", "") if wifi_conn else "",
                                    "signal": wifi_conn.get("signal", "") if wifi_conn else "",
                                    "session_id": self._active_session_id,
                                },
                            )
                        wifi_ssid = ""
                    self.send(
                        ws,
                        {
                            "type": "heartbeat",
                            "locked": self.locked,
                            "cpu_pct": psutil.cpu_percent(),
                            "ram_pct": psutil.virtual_memory().percent,
                            "usb_write_enabled": self.usb_write_enabled,
                            "wifi_ssid": wifi_ssid,
                            "visible_wifis": self._cached_wifis,
                            "processes": self._cached_procs,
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
                    if msg.get("emergency_pin_hash"):
                        set_synced_pin_hash(str(msg["emergency_pin_hash"]))
                    self.banned_apps = msg.get("banned_apps") or []
                    self.tamper_exempt_tools = msg.get("tamper_exempt_tools") or []
                    if isinstance(msg.get("allowed_wifis"), list):
                        self.allowed_wifis = msg["allowed_wifis"]
                    self.usb_write_enabled = bool(msg.get("usb_write_enabled", False))
                    set_usb_write_protect(readonly=not self.usb_write_enabled)
                    new_sid = msg.get("session_id")
                    vault_enabled = bool(msg.get("vault_enabled", False))
                    if msg.get("status") == "active" and isinstance(new_sid, int) and new_sid > 0 and new_sid != self._active_session_id:
                        self._active_session_id = new_sid
                        self._vault_enabled = vault_enabled
                        self.session_approved_wifis.clear()
                        if vault_enabled:
                            self.emit("vault_status", "Profil dosyalarınız indiriliyor…")
                            threading.Thread(
                                target=self._run_vault_down,
                                args=(new_sid,),
                                daemon=True,
                            ).start()
                    elif msg.get("status") == "active":
                        self._vault_enabled = vault_enabled
                    self.emit("message", msg)
                elif kind == "wifi_grant":
                    ssid = str(msg.get("ssid", "")).strip()
                    if msg.get("allowed") is True and ssid:
                        self.session_approved_wifis.add(ssid.lower())
                        self.emit("message", {"type": "show_message", "title": "Wi-Fi İzni Onaylandı", "body": f"'{ssid}' ağına bu oturum boyunca bağlanabilirsiniz.", "level": "info", "sound": True})
                    else:
                        if ssid:
                            self.session_approved_wifis.discard(ssid.lower())
                        else:
                            self.session_approved_wifis.clear()
                        disconnect_wifi()
                elif kind == "usb_write_grant":
                    self.usb_write_enabled = bool(msg.get("enabled", False))
                    set_usb_write_protect(readonly=not self.usb_write_enabled)
                    self.emit("message", msg)
                elif kind == "session_end":
                    self.usb_write_enabled = False
                    self.session_approved_wifis.clear()
                    set_usb_write_protect(readonly=True)
                    if self._streamer:
                        self._streamer.stop()
                    ended_sid = self._active_session_id
                    was_vault_enabled = self._vault_enabled
                    self._active_session_id = None
                    self._vault_enabled = False
                    if ended_sid and was_vault_enabled:
                        self.emit("vault_status", "Profil dosyalarınız yedekleniyor…")
                        threading.Thread(
                            target=self._run_vault_up,
                            args=(ended_sid,),
                            daemon=True,
                        ).start()
                    elif msg.get("close_apps") is True:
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
                elif kind == "screen_snapshot":
                    def _take_snap():
                        from .screen_share import capture_jpeg_b64
                        frame = capture_jpeg_b64()
                        if frame:
                            b64, w, h = frame
                            try:
                                self.send(ws, {"type": "screen_frame", "mime": "image/jpeg", "data_b64": b64, "width": w, "height": h, "snapshot": True})
                            except Exception:
                                pass
                    threading.Thread(target=_take_snap, daemon=True).start()
                elif kind == "remote_input":
                    if self._streamer and self._streamer.active:
                        from .remote_control import handle_remote_input
                        handle_remote_input(msg)
                elif kind == "voice_audio":
                    from .remote_control import play_voice_chunk
                    play_voice_chunk(str(msg.get("wav_b64") or ""))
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

    def _run_vault_down(self, session_id: int) -> None:
        _, _, text = sync_down(self._http_base, self._token, self.pc_id, session_id)
        self.emit("vault_status", text)

    def _run_vault_up(self, session_id: int) -> None:
        _, _, text = sync_up_and_wipe(self._http_base, self._token, self.pc_id, session_id)
        self.emit("vault_status", text)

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
                    ping_interval=15,
                    ping_timeout=20,
                    max_size=2_000_000,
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
            delay = min(5, delay * 2)
