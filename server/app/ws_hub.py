from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Set

from fastapi import WebSocket

from .config import DISCOVERY_PORT, HTTP_PORT, IS_VERCEL, SCHOOL_NAME
from .db import Database, VAULT_MAX_TOTAL_BYTES
from .school_feed import get_school_news

log = logging.getLogger("aksu.hub")


class DiscoveryProtocol(asyncio.DatagramProtocol):
    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: Any) -> None:
        try:
            msg = json.loads(data.decode("utf-8"))
            if msg.get("type") == "AKSU_DISCOVER":
                reply = json.dumps({
                    "type": "AKSU_SERVER_HERE",
                    "http_port": HTTP_PORT,
                    "ws_path": "/ws/agent/{pc_id}",
                    "server_name": SCHOOL_NAME,
                }).encode("utf-8")
                self.transport.sendto(reply, addr)
        except Exception:
            pass


class Hub:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.agents: Dict[str, WebSocket] = {}
        self.admins: Set[WebSocket] = set()
        self.pc_wifi: Dict[str, Dict[str, Any]] = {}
        self.pc_live: Dict[str, Dict[str, Any]] = {}
        self._ticker_task: asyncio.Task[Any] | None = None
        self._udp_transport: asyncio.BaseTransport | None = None

    def enrich_pc(self, pc: Dict[str, Any]) -> Dict[str, Any]:
        pid = pc["pc_id"]
        wifi = self.pc_wifi.get(pid, {})
        pc["wifi_ssid"] = wifi.get("wifi_ssid", "")
        pc["visible_wifis"] = wifi.get("visible_wifis", [])
        live = self.pc_live.get(pid)
        if live:
            pc["online"] = pid in self.agents
            if live.get("locked") is not None:
                pc["locked"] = bool(live["locked"])
            pc["cpu_pct"] = live.get("cpu_pct", pc.get("cpu_pct", 0.0))
            pc["ram_pct"] = live.get("ram_pct", pc.get("ram_pct", 0.0))
            pc["active_window"] = live.get("active_window", pc.get("active_window", ""))
            pc["processes"] = live.get("processes", pc.get("processes", []))
            if live.get("last_seen"):
                pc["last_seen"] = live["last_seen"]
        return pc

    async def start(self) -> None:
        if not IS_VERCEL:
            loop = asyncio.get_running_loop()
            try:
                transport, _ = await loop.create_datagram_endpoint(
                    DiscoveryProtocol,
                    local_addr=("0.0.0.0", DISCOVERY_PORT),
                    allow_broadcast=True,
                )
                self._udp_transport = transport
                log.info("UDP Auto-Discovery listening on port %s", DISCOVERY_PORT)
            except OSError as exc:
                log.warning("UDP discovery port %s unavailable: %s", DISCOVERY_PORT, exc)
        self._ticker_task = asyncio.create_task(self._ticker_loop())

    async def stop(self) -> None:
        if self._ticker_task:
            self._ticker_task.cancel()
        if self._udp_transport:
            self._udp_transport.close()

    async def _ticker_loop(self) -> None:
        last_tick = time.monotonic()
        while True:
            await asyncio.sleep(3)
            now_m = time.monotonic()
            elapsed = max(1, int(round(now_m - last_tick)))
            last_tick = now_m
            try:
                events = await asyncio.to_thread(self.db.tick_active_sessions, elapsed)
                for s in events["warn_5m"]:
                    await self.send_to_agent(s["pc_id"], {
                        "type": "show_message",
                        "title": "Süre Uyarısı",
                        "body": "Oturumunuzun bitmesine 5 dakika kaldı. Çalışmalarınızı kaydetmeyi unutmayın.",
                        "level": "warning",
                        "sound": True,
                    })
                for s in events["warn_1m"]:
                    await self.send_to_agent(s["pc_id"], {
                        "type": "show_message",
                        "title": "Son 1 Dakika!",
                        "body": "Süreniz 1 dakika içinde dolacak. Uzatma için nöbetçiden süre isteyebilirsiniz.",
                        "level": "urgent",
                        "sound": True,
                    })
                for s in events["expired"]:
                    # Lock screen WITHOUT closing apps so student work is preserved if extended
                    await self.send_to_agent(s["pc_id"], {
                        "type": "session_end",
                        "close_apps": False,
                        "reason": "Süreniz doldu. Uzatma için nöbetçiye başvurabilirsiniz.",
                    })
                    self.db.add_log(
                        "session_expired",
                        f"{s['pc_id']} süresi doldu, ekran kilitlendi (uygulamalar korundu)",
                        pc_id=s["pc_id"],
                        student_name=s["student_name"],
                    )
                    await self.broadcast_pc_update(s["pc_id"])
                for u in events["usb_expired"]:
                    await self.send_to_agent(u["pc_id"], {"type": "usb_write_grant", "enabled": False, "duration_minutes": 0})
                    self.db.add_log("usb_write_expired", f"{u['pc_id']} geçici USB yazma izni sona erdi", pc_id=u["pc_id"])
                    await self.broadcast_pc_update(u["pc_id"])
            except asyncio.CancelledError:
                break
            except Exception as exc:
                log.exception("Ticker error: %s", exc)

    async def send_to_agent(self, pc_id: str, message: Dict[str, Any]) -> bool:
        ws = self.agents.get(pc_id)
        if not ws:
            return False
        try:
            await ws.send_json(message)
            return True
        except Exception:
            self.agents.pop(pc_id, None)
            self.db.set_pc_online(pc_id, False)
            return False

    async def push_session_state(self, pc_id: str) -> None:
        pc = await asyncio.to_thread(self.db.get_pc, pc_id)
        if not pc:
            return
        settings = await asyncio.to_thread(self.db.get_settings)
        news = await asyncio.to_thread(get_school_news, 6)
        sess = pc.get("session")
        vault_used = 0
        auth_method = (sess.get("auth_method") if sess else None) or "password"
        vault_enabled = bool(sess and auth_method == "password")
        last_session_info = ""
        if sess and sess.get("student_no"):
            st = await asyncio.to_thread(self.db.get_student_by_no, sess["student_no"])
            if st and vault_enabled:
                vault_used = int(st.get("vault_used_bytes") or 0)
            prev_s = await asyncio.to_thread(self.db.get_last_ended_session_for_student, sess["student_no"], sess.get("id"))
            if prev_s and prev_s.get("started_at"):
                ts = str(prev_s["started_at"]).replace("T", " ")[:16]
                tag = " (Misafir)" if prev_s.get("auth_method") != "password" else ""
                last_session_info = f"Son kullanım: {ts} • {prev_s['pc_id']}{tag}"
        common_extra = {
            "banned_apps": settings.get("banned_apps", []),
            "tamper_exempt_tools": settings.get("tamper_exempt_tools", []),
            "allowed_wifis": settings.get("allowed_wifis", ["FATIH", "f@tih", "MEB"]),
            "library_rules": settings.get("library_rules", []),
            "school_announcement": settings.get("school_announcement", ""),
            "school_news": news,
            "bell_schedule": settings.get("bell_schedule", []),
            "emergency_pin_hash": settings.get("emergency_pin_hash", ""),
            "vault_enabled": vault_enabled,
            "auth_method": auth_method,
            "last_session_info": last_session_info,
            "vault_used_bytes": vault_used,
            "vault_quota_bytes": VAULT_MAX_TOTAL_BYTES,
        }
        if sess and sess["status"] in ("active", "paused"):
            payload = {
                "type": "session_state",
                "status": sess["status"],
                "session_id": sess["id"],
                "student_name": sess["student_name"],
                "student_no": sess["student_no"],
                "class_name": sess["class_name"],
                "remaining_seconds": sess["remaining_seconds"],
                "unlimited": bool(sess["unlimited"]),
                "ends_at": sess["ends_at"],
                "usb_write_enabled": bool(pc["usb_write_enabled"]),
                "usb_write_until": pc.get("usb_write_until"),
                **common_extra,
            }
        else:
            payload = {
                "type": "session_state",
                "status": "locked",
                "session_id": None,
                "student_name": "",
                "student_no": "",
                "class_name": "",
                "remaining_seconds": 0,
                "unlimited": False,
                "ends_at": None,
                "usb_write_enabled": False,
                "usb_write_until": None,
                **common_extra,
            }
        await self.send_to_agent(pc_id, payload)

    async def broadcast_admins(self, message: Dict[str, Any]) -> None:
        dead: List[WebSocket] = []
        for ws in list(self.admins):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.admins.discard(ws)

    async def broadcast_pc_update(self, pc_id: str) -> None:
        pc = await asyncio.to_thread(self.db.get_pc, pc_id)
        if pc:
            await self.broadcast_admins({"type": "pc_updated", "pc": self.enrich_pc(pc)})

    async def send_floor_snapshot(self, ws: WebSocket) -> None:
        pcs = await asyncio.to_thread(self.db.list_pcs)
        notifs = await asyncio.to_thread(self.db.list_notifications, "pending", 30)
        await ws.send_json({
            "type": "floor_snapshot",
            "pcs": [self.enrich_pc(p) for p in pcs],
            "notifications": notifs,
        })
