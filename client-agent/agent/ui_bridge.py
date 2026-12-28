"""Authenticated local WebSocket bridge between the headless Python agent and Electron Liquid Glass UI."""
from __future__ import annotations

import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Set
from urllib.parse import parse_qs, urlsplit

from websockets.sync.server import serve

from .hardening import (
    KeyboardLocker,
    set_taskbar_visible,
    verify_emergency_pin,
    write_clean_exit_flag,
)
from .session import REQUEST_NAMES, Session
from .usb_guard import list_removable_drives
from .ws_client import Client, discover, endpoint

ELECTRON_UI_DIR = Path(__file__).resolve().parents[1] / "electron-ui"


def find_electron_launch_cmd() -> Optional[list[str]]:
    """Return command to launch Electron UI if available, else None."""
    dist_exe = ELECTRON_UI_DIR / "dist-electron" / "win-unpacked" / "AksuOgrenciUI.exe"
    if dist_exe.exists():
        return [str(dist_exe)]
    electron_bin = ELECTRON_UI_DIR / "node_modules" / ".bin" / ("electron.cmd" if sys.platform == "win32" else "electron")
    if electron_bin.exists() and (ELECTRON_UI_DIR / "dist" / "index.html").exists():
        return [str(electron_bin), str(ELECTRON_UI_DIR)]
    global_el = shutil.which("electron")
    if global_el and (ELECTRON_UI_DIR / "dist" / "index.html").exists():
        return [global_el, str(ELECTRON_UI_DIR)]
    return None


class ElectronUIBridge:
    def __init__(
        self,
        pc_id: str,
        client: Optional[Client] = None,
        setup_mode: bool = False,
        server_hint: str = "",
    ) -> None:
        self.pc_id = pc_id
        self.client = client
        self.setup_mode = setup_mode
        self.server_hint = server_hint
        self.session = Session()
        self.outbox: Optional[queue.Queue] = None
        self.denied = False
        self.token = secrets.token_urlsafe(24)
        self._conns: Set[Any] = set()
        self._conn_lock = threading.Lock()
        self._stop = threading.Event()
        self._locker: Optional[KeyboardLocker] = None
        self._watch_banner: Optional[Dict[str, Any]] = None
        self._tamper: Optional[Dict[str, Any]] = None
        self._feedback = ""
        self._school_announcement = ""
        self._school_news: list[Dict[str, str]] = []
        self._bell_schedule: Any = {}
        self._vault_used_bytes = 0
        self._vault_quota_bytes = 50 * 1024 * 1024
        self._vault_enabled = False
        self._auth_method = "password"
        self._last_session_info = ""
        self._server = None
        self.port = 0

    def _snapshot(self) -> Dict[str, Any]:
        now = time.monotonic()
        return {
            "type": "state",
            "mode": "setup" if self.setup_mode else ("demo" if not self.client else "live"),
            "pc_id": self.pc_id,
            "server_hint": self.server_hint,
            "online": bool(self.outbox) or (self.client is None and not self.setup_mode),
            "denied": self.denied,
            "status": self.session.status,
            "student_name": self.session.student,
            "remaining_seconds": int(self.session.remaining(now)),
            "unlimited": bool(self.session.unlimited),
            "usb_approved": bool(self.session.usb_approved),
            "usb_clock": self.session.usb_clock(now),
            "rules": list(self.session.rules),
            "feedback": self._feedback,
            "watch_banner": self._watch_banner,
            "tamper": self._tamper,
            "drives": list_removable_drives(),
            "school_announcement": self._school_announcement,
            "school_news": self._school_news,
            "bell_schedule": self._bell_schedule,
            "vault_used_bytes": self._vault_used_bytes,
            "vault_quota_bytes": self._vault_quota_bytes,
            "vault_enabled": self._vault_enabled,
            "auth_method": self._auth_method,
            "last_session_info": self._last_session_info,
        }

    def _broadcast(self, payload: Dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False)
        with self._conn_lock:
            dead = []
            for ws in list(self._conns):
                try:
                    ws.send(raw)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self._conns.discard(ws)

    def _handle_ws(self, ws: Any) -> None:
        req = getattr(ws, "request", None)
        path = getattr(req, "path", "") if req else ""
        qs = parse_qs(urlsplit(path).query)
        presented = (qs.get("token") or [""])[0]
        if not presented or not secrets.compare_digest(presented, self.token):
            ws.close(code=4401, reason="unauthorized")
            return
        with self._conn_lock:
            self._conns.add(ws)
        try:
            ws.send(json.dumps(self._snapshot(), ensure_ascii=False))
            for raw in ws:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    self._handle_ui_command(ws, msg)
        finally:
            with self._conn_lock:
                self._conns.discard(ws)

    def _send_agent_request(self, kind: str, **fields: Any) -> None:
        now = time.monotonic()
        try:
            req = self.session.request(kind, **fields)
        except ValueError as exc:
            self._feedback = str(exc)
            self._broadcast(self._snapshot())
            return
        if not self.client:
            # Demo mode auto-approval
            if req["type"] == "usb_write_request":
                self._apply_agent_message({"type": "usb_write_grant", "enabled": True, "duration_minutes": 15})
            else:
                secs = self.session.remaining(now) + req["requested_minutes"] * 60
                self._apply_agent_message({
                    "type": "session_state",
                    "status": "active",
                    "student_name": "Demo Öğrenci",
                    "session_id": 1,
                    "remaining_seconds": secs,
                    "usb_write_enabled": self.session.usb_approved,
                })
            return
        if not self.outbox:
            self._feedback = "Sunucuya bağlanılıyor…"
            self._broadcast(self._snapshot())
            return
        try:
            self.session.track(req, now)
            self.outbox.put_nowait(req)
            self._feedback = f"{REQUEST_NAMES.get(kind, 'Talep')} gönderiliyor…"
        except Exception as exc:
            self._feedback = str(exc)
        self._broadcast(self._snapshot())

    def _handle_ui_command(self, ws: Any, msg: Dict[str, Any]) -> None:
        cmd = msg.get("type")
        if cmd == "session_request":
            self._send_agent_request(
                "session_request",
                student_no=msg.get("student_no", ""),
                password=msg.get("password", ""),
                minutes=int(msg.get("minutes") or 40),
            )
        elif cmd == "extend_request":
            self._send_agent_request(
                "extend_request",
                minutes=int(msg.get("minutes") or 40),
                reason=msg.get("reason", ""),
            )
        elif cmd == "usb_write_request":
            self._send_agent_request(
                "usb_write_request",
                drive=msg.get("drive", "TÜM USB"),
                reason=msg.get("reason", ""),
            )
        elif cmd == "setup_password":
            student_no = str(msg.get("student_no") or "").strip()
            setup_code = str(msg.get("setup_code") or "").strip()
            new_password = str(msg.get("new_password") or "").strip()
            if not student_no or not setup_code or len(new_password) < 4:
                self._feedback = "Okul no, 6 haneli kod ve en az 4 karakterli şifre gerekli."
                self._broadcast(self._snapshot())
                return
            if not self.client:
                self._feedback = "Demo: Şifreniz oluşturuldu. Şimdi giriş yapabilirsiniz."
                self._broadcast({"type": "toast", "message": self._feedback})
                self._broadcast(self._snapshot())
                return
            if not self.outbox:
                self._feedback = "Sunucuya bağlanılıyor…"
                self._broadcast(self._snapshot())
                return
            try:
                self.outbox.put_nowait({
                    "type": "setup_password",
                    "student_no": student_no,
                    "setup_code": setup_code,
                    "new_password": new_password,
                    "request_id": f"pw-{int(time.time() * 1000)}",
                })
                self._feedback = "Şifre oluşturuluyor…"
            except Exception:
                self._feedback = "Talep kuyruğu dolu."
            self._broadcast(self._snapshot())
        elif cmd == "help_request":
            category = str(msg.get("category") or "Yardım").strip()
            detail = str(msg.get("detail") or "").strip()
            if self.outbox:
                try:
                    self.outbox.put_nowait({
                        "type": "help_request",
                        "category": category,
                        "detail": detail,
                        "student_name": self.session.student,
                    })
                    self._feedback = "Yardım / arıza talebi nöbetçiye iletildi."
                except Exception:
                    self._feedback = "Talep kuyruğu dolu."
            else:
                self._feedback = "Demo: Yardım / arıza talebi iletildi."
            self._broadcast(self._snapshot())
        elif cmd == "demo_end":
            if not self.client:
                self._apply_agent_message({"type": "session_end", "reason": "Demo oturumu sonlandırıldı."})
        elif cmd == "verify_pin":
            ok = verify_emergency_pin(str(msg.get("pin") or ""))
            ws.send(json.dumps({"type": "pin_result", "ok": ok, "target": msg.get("target", "admin")}))
            if ok and msg.get("target") == "tamper":
                self._tamper = None
                self._broadcast(self._snapshot())
        elif cmd == "admin_action":
            if not verify_emergency_pin(str(msg.get("pin") or "")):
                ws.send(json.dumps({"type": "pin_result", "ok": False, "target": "admin"}))
                return
            action = str(msg.get("action") or "")
            write_clean_exit_flag()
            if self._locker:
                self._locker.stop()
            set_taskbar_visible(True)
            if action == "exit_kiosk":
                self._stop.set()
            elif sys.platform == "win32":
                flags = 0x08000000
                if action == "switch_admin":
                    subprocess.Popen(["shutdown", "/l"], creationflags=flags)
                elif action == "restart":
                    subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=flags)
                elif action == "shutdown":
                    subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=flags)
        elif cmd == "discover":
            pc = str(msg.get("pc_id") or self.pc_id)
            try:
                found = discover(pc)
            except OSError:
                found = []
            ws.send(json.dumps({"type": "discover_result", "servers": found}))
        elif cmd == "setup_demo":
            self.pc_id = str(msg.get("pc_id") or self.pc_id)
            self.setup_mode = False
            self.client = None
            self._broadcast(self._snapshot())
        elif cmd == "setup_connect":
            pc = str(msg.get("pc_id") or self.pc_id)
            srv = str(msg.get("server") or "").strip()
            sec = str(msg.get("secret") or "").strip()
            allow_ins = bool(msg.get("allow_insecure"))
            try:
                url = endpoint(srv, pc, allow_ins)
                cli = Client(pc, url, sec)
            except ValueError as exc:
                ws.send(json.dumps({"type": "setup_error", "message": str(exc)}))
                return
            self.pc_id = pc
            self.client = cli
            self.setup_mode = False
            threading.Thread(target=cli.run, daemon=True).start()
            self._broadcast(self._snapshot())

    def _apply_agent_message(self, msg: Dict[str, Any]) -> None:
        kind = msg.get("type")
        if kind == "show_message":
            self._broadcast({"type": "announce", "message": msg})
            return
        if kind == "screen_watch_start":
            self._watch_banner = {
                "banner_text": msg.get("banner_text") or "EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR",
                "operator": msg.get("operator") or "Nöbetçi",
            }
            self._broadcast(self._snapshot())
            return
        if kind == "screen_watch_stop":
            self._watch_banner = None
            self._broadcast(self._snapshot())
            return
        if kind == "dismiss_tamper":
            self._tamper = None
            self._broadcast(self._snapshot())
            return
        if kind == "tamper_alert":
            self._tamper = {
                "event": msg.get("event") or "tamper_alert",
                "student_name": msg.get("student_name") or self.session.student or "",
                "detail": msg.get("detail") or "İstemciye yetkisiz müdahale tespit edildi.",
            }
            self._broadcast(self._snapshot())
            return

        if kind == "request_result" and msg.get("request_type") == "setup_password":
            approved = msg.get("decision") == "approved" or bool(msg.get("approved"))
            text = str(msg.get("reason") or msg.get("message") or ("Şifreniz oluşturuldu." if approved else "Şifre oluşturulamadı."))
            self._feedback = text
            self._broadcast({"type": "toast", "message": text})
            self._broadcast(self._snapshot())
            return

        if kind == "session_state":
            if "school_announcement" in msg:
                self._school_announcement = str(msg.get("school_announcement") or "")
            if isinstance(msg.get("school_news"), list):
                self._school_news = msg["school_news"]
            if isinstance(msg.get("bell_schedule"), (list, dict)):
                self._bell_schedule = msg["bell_schedule"]
            if msg.get("vault_used_bytes") is not None:
                self._vault_used_bytes = int(msg.get("vault_used_bytes") or 0)
            if msg.get("vault_quota_bytes") is not None:
                self._vault_quota_bytes = int(msg.get("vault_quota_bytes") or (50 * 1024 * 1024))
            self._vault_enabled = bool(msg.get("vault_enabled", False))
            self._auth_method = str(msg.get("auth_method") or "password")
            self._last_session_info = str(msg.get("last_session_info") or "")
        elif kind == "session_end":
            self._vault_enabled = False
            self._last_session_info = ""

        feedback = self.session.apply(msg, time.monotonic())
        if feedback:
            self._feedback = feedback
        if self._locker and self.client:
            self._locker.set_locked(self.session.status != "active")
        self._broadcast(self._snapshot())

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            if self.client:
                for _ in range(32):
                    try:
                        event, data = self.client.events.get_nowait()
                    except queue.Empty:
                        break
                    if event == "online":
                        self.outbox = data
                        self._broadcast(self._snapshot())
                    elif event in ("offline", "denied"):
                        self.denied = event == "denied"
                        self.outbox = None
                        self._apply_agent_message({"type": "session_end", "reason": data})
                    elif event == "sent":
                        self._feedback = f"{REQUEST_NAMES.get(data, 'Talep')} gönderildi. Nöbetçi onayı bekleniyor."
                        self._broadcast(self._snapshot())
                    elif event == "vault_status":
                        self._broadcast({"type": "toast", "message": str(data)})
                    else:
                        self._apply_agent_message(data)
            now = time.monotonic()
            expired = self.session.tick(now)
            if expired:
                self._apply_agent_message({"type": "session_end", "reason": expired})
            if self.client:
                self.client.locked = self.session.status != "active"
            self._stop.wait(0.2)

    def run(self) -> None:
        cmd = find_electron_launch_cmd()
        if not cmd:
            raise RuntimeError("Electron UI derlemesi bulunamadı.")

        self._server = serve(self._handle_ws, "127.0.0.1", 0)
        self.port = self._server.socket.getsockname()[1]
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        threading.Thread(target=self._poll_loop, daemon=True).start()

        if self.client:
            self._locker = KeyboardLocker(
                on_emergency_shortcut=lambda: self._broadcast({"type": "open_admin_pin"})
            )
            self._locker.set_locked(True)
            threading.Thread(target=self.client.run, daemon=True).start()

        env = os.environ.copy()
        env["AKSU_BRIDGE_URL"] = f"ws://127.0.0.1:{self.port}?token={self.token}"
        env["AKSU_KIOSK_MODE"] = "1" if self.client else "0"
        proc = subprocess.Popen(cmd, env=env)
        try:
            while not self._stop.is_set() and proc.poll() is None:
                time.sleep(0.2)
        finally:
            self._stop.set()
            if proc.poll() is None:
                proc.terminate()
            if self._locker:
                self._locker.stop()
            if self.client:
                self.client.stopped.set()
            if self._server:
                self._server.shutdown()
