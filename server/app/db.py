from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .auth import hash_password
from .config import DB_PATH, DEFAULT_PC_COUNT, SCHOOL_NAME


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_defaults()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS operators (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'duty')),
                    password_hash TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_no TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    class_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pcs (
                    pc_id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    mac_address TEXT NOT NULL DEFAULT '',
                    ip_address TEXT NOT NULL DEFAULT '',
                    hostname TEXT NOT NULL DEFAULT '',
                    os_info TEXT NOT NULL DEFAULT 'Windows 11',
                    online INTEGER NOT NULL DEFAULT 0,
                    locked INTEGER NOT NULL DEFAULT 1,
                    cpu_pct REAL NOT NULL DEFAULT 0,
                    ram_pct REAL NOT NULL DEFAULT 0,
                    usb_write_enabled INTEGER NOT NULL DEFAULT 0,
                    usb_write_until TEXT,
                    active_window TEXT NOT NULL DEFAULT '',
                    processes_json TEXT NOT NULL DEFAULT '[]',
                    watching_by TEXT,
                    tamper_active INTEGER NOT NULL DEFAULT 0,
                    last_heartbeat TEXT
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pc_id TEXT NOT NULL REFERENCES pcs(pc_id),
                    student_id INTEGER REFERENCES students(id),
                    student_no TEXT NOT NULL DEFAULT '',
                    student_name TEXT NOT NULL,
                    class_name TEXT NOT NULL DEFAULT '',
                    operator_username TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active', 'paused', 'expired_locked', 'ended')),
                    unlimited INTEGER NOT NULL DEFAULT 0,
                    duration_seconds INTEGER NOT NULL DEFAULT 0,
                    remaining_seconds INTEGER NOT NULL DEFAULT 0,
                    started_at TEXT NOT NULL,
                    ends_at TEXT,
                    ended_at TEXT,
                    warned_5m INTEGER NOT NULL DEFAULT 0,
                    warned_1m INTEGER NOT NULL DEFAULT 0,
                    notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pc_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'info',
                    title TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected', 'dismissed')),
                    resolved_by TEXT,
                    created_at TEXT NOT NULL,
                    resolved_at TEXT
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'info',
                    pc_id TEXT NOT NULL DEFAULT '',
                    operator_username TEXT NOT NULL DEFAULT 'system',
                    student_name TEXT NOT NULL DEFAULT '',
                    message TEXT NOT NULL,
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );
                """
            )

    def _seed_defaults(self) -> None:
        with self.connect() as conn:
            # Default 8 student PCs
            for i in range(1, DEFAULT_PC_COUNT + 1):
                pc_id = f"PC-{i:02d}"
                conn.execute(
                    "INSERT OR IGNORE INTO pcs (pc_id, label) VALUES (?, ?)",
                    (pc_id, pc_id),
                )

            # Default operators (Admin Teacher + Duty Student)
            op_count = conn.execute("SELECT COUNT(*) FROM operators").fetchone()[0]
            if op_count == 0:
                now = now_iso()
                conn.execute(
                    "INSERT INTO operators (username, full_name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    ("ogretmen", "Kütüphane Öğretmeni", "admin", hash_password("aksu2026"), now),
                )
                conn.execute(
                    "INSERT INTO operators (username, full_name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    ("nobetci", "Nöbetçi Öğrenci", "duty", hash_password("nobetci2026"), now),
                )

            # Default settings
            defaults = {
                "school_name": SCHOOL_NAME,
                "emergency_pin": "2026",
                "banned_apps": ["steam.exe", "epicgameslauncher.exe", "valorant.exe", "riotclientservices.exe", "robloxplayerbeta.exe", "cs2.exe"],
                "library_rules": [
                    "Bilgisayarlar yalnızca ders, araştırma ve ödev amaçlı kullanılabilir.",
                    "USB bellekler varsayılan olarak salt okunurdur; dosya yazmak için nöbetçiden izin isteyin.",
                    "Sistem dosyalarına veya kilit ekranına müdahale tespit edildiğinde nöbetçiye otomatik alarm gider.",
                    "Süreniz dolduğunda ekran kilitlenir; uzatma için nöbetçiye başvurabilirsiniz.",
                ],
                "quick_durations": [
                    {"label": "10 dk (Teneffüs)", "minutes": 10},
                    {"label": "40 dk (1 Ders)", "minutes": 40},
                    {"label": "80 dk (2 Ders)", "minutes": 80},
                ],
                "usb_default_readonly": True,
                "screen_watch_notice_seconds": 3,
            }
            for k, v in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value_json) VALUES (?, ?)",
                    (k, json.dumps(v, ensure_ascii=False)),
                )

    # ---------- Settings ----------
    def get_settings(self) -> Dict[str, Any]:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
            return {r["key"]: json.loads(r["value_json"]) for r in rows}

    def update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self.connect() as conn:
            for k, v in updates.items():
                conn.execute(
                    "INSERT INTO settings (key, value_json) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                    (k, json.dumps(v, ensure_ascii=False)),
                )
        return self.get_settings()

    # ---------- Operators ----------
    def get_operator_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM operators WHERE username = ? AND active = 1", (username,)).fetchone()
            return dict(row) if row else None

    def list_operators(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, username, full_name, role, active, created_at FROM operators ORDER BY id"
            ).fetchall()
            return [dict(r) for r in rows]

    def create_operator(self, username: str, full_name: str, role: str, password: str) -> Dict[str, Any]:
        now = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO operators (username, full_name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (username.strip().lower(), full_name.strip(), role, hash_password(password), now),
            )
            row = conn.execute(
                "SELECT id, username, full_name, role, active, created_at FROM operators WHERE id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def delete_operator(self, operator_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM operators WHERE id = ? AND username != 'ogretmen'", (operator_id,))
            return cur.rowcount > 0

    # ---------- Students ----------
    def search_students(self, query: str = "", class_name: str = "", limit: int = 100) -> List[Dict[str, Any]]:
        q = f"%{query.strip()}%"
        with self.connect() as conn:
            sql = "SELECT * FROM students WHERE 1=1"
            params: List[Any] = []
            if query.strip():
                sql += " AND (student_no LIKE ? OR LOWER(full_name) LIKE LOWER(?) OR LOWER(class_name) LIKE LOWER(?))"
                params.extend([q, q, q])
            if class_name.strip():
                sql += " AND class_name = ?"
                params.append(class_name.strip())
            sql += " ORDER BY class_name, full_name LIMIT ?"
            params.append(limit)
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_student_by_no(self, student_no: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (student_no.strip(),)).fetchone()
            return dict(row) if row else None

    def upsert_student(self, student_no: str, full_name: str, class_name: str) -> Dict[str, Any]:
        now = now_iso()
        s_no = student_no.strip()
        f_name = " ".join(full_name.strip().split())
        c_name = class_name.strip().upper()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO students (student_no, full_name, class_name, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(student_no) DO UPDATE SET
                    full_name = excluded.full_name,
                    class_name = CASE WHEN excluded.class_name != '' THEN excluded.class_name ELSE students.class_name END
                """,
                (s_no, f_name, c_name, now),
            )
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (s_no,)).fetchone()
            return dict(row)

    def bulk_upsert_students(self, items: List[Dict[str, str]]) -> Dict[str, int]:
        added = 0
        updated = 0
        now = now_iso()
        with self.connect() as conn:
            for item in items:
                s_no = item["student_no"].strip()
                f_name = " ".join(item["full_name"].strip().split())
                c_name = item.get("class_name", "").strip().upper()
                exists = conn.execute("SELECT 1 FROM students WHERE student_no = ?", (s_no,)).fetchone()
                if exists:
                    conn.execute(
                        "UPDATE students SET full_name = ?, class_name = ? WHERE student_no = ?",
                        (f_name, c_name, s_no),
                    )
                    updated += 1
                else:
                    conn.execute(
                        "INSERT INTO students (student_no, full_name, class_name, created_at) VALUES (?, ?, ?, ?)",
                        (s_no, f_name, c_name, now),
                    )
                    added += 1
        return {"added": added, "updated": updated, "total": added + updated}

    def list_classes(self) -> List[str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT DISTINCT class_name FROM students WHERE class_name != '' ORDER BY class_name").fetchall()
            return [r["class_name"] for r in rows]

    # ---------- PCs & Sessions ----------
    def get_active_session_for_pc(self, pc_id: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE pc_id = ? AND status IN ('active', 'paused', 'expired_locked') ORDER BY id DESC LIMIT 1",
                (pc_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_pc(self, pc_id: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM pcs WHERE pc_id = ?", (pc_id,)).fetchone()
            if not row:
                return None
            pc = dict(row)
            pc["processes"] = json.loads(pc.pop("processes_json", "[]") or "[]")
            pc["online"] = bool(pc["online"])
            pc["locked"] = bool(pc["locked"])
            pc["usb_write_enabled"] = bool(pc["usb_write_enabled"])
            pc["tamper_active"] = bool(pc["tamper_active"])
            sess = conn.execute(
                "SELECT * FROM sessions WHERE pc_id = ? AND status IN ('active', 'paused', 'expired_locked') ORDER BY id DESC LIMIT 1",
                (pc_id,),
            ).fetchone()
            pc["session"] = dict(sess) if sess else None
            if pc["session"]:
                pc["session"]["unlimited"] = bool(pc["session"]["unlimited"])
            return pc

    def list_pcs(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            ids = [r["pc_id"] for r in conn.execute("SELECT pc_id FROM pcs ORDER BY pc_id").fetchall()]
        return [pc for pc_id in ids if (pc := self.get_pc(pc_id)) is not None]

    def register_pc(self, pc_id: str, hostname: str = "", mac: str = "", ip: str = "", os_info: str = "Windows 11") -> Dict[str, Any]:
        now = now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO pcs (pc_id, label, hostname, mac_address, ip_address, os_info, online, last_heartbeat)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(pc_id) DO UPDATE SET
                    hostname = CASE WHEN excluded.hostname != '' THEN excluded.hostname ELSE pcs.hostname END,
                    mac_address = CASE WHEN excluded.mac_address != '' THEN excluded.mac_address ELSE pcs.mac_address END,
                    ip_address = CASE WHEN excluded.ip_address != '' THEN excluded.ip_address ELSE pcs.ip_address END,
                    os_info = CASE WHEN excluded.os_info != '' THEN excluded.os_info ELSE pcs.os_info END,
                    online = 1,
                    last_heartbeat = excluded.last_heartbeat
                """,
                (pc_id, pc_id, hostname, mac, ip, os_info, now),
            )
        return self.get_pc(pc_id)  # type: ignore[return-value]

    def update_pc_heartbeat(
        self,
        pc_id: str,
        locked: Optional[bool] = None,
        cpu_pct: float = 0.0,
        ram_pct: float = 0.0,
        usb_write_enabled: Optional[bool] = None,
        active_window: str = "",
        processes: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        now = now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE pcs SET
                    online = 1,
                    locked = COALESCE(?, locked),
                    cpu_pct = ?,
                    ram_pct = ?,
                    usb_write_enabled = COALESCE(?, usb_write_enabled),
                    active_window = ?,
                    processes_json = ?,
                    last_heartbeat = ?
                WHERE pc_id = ?
                """,
                (
                    None if locked is None else int(locked),
                    cpu_pct,
                    ram_pct,
                    None if usb_write_enabled is None else int(usb_write_enabled),
                    active_window,
                    json.dumps(processes or [], ensure_ascii=False),
                    now,
                    pc_id,
                ),
            )
        return self.get_pc(pc_id)

    def set_pc_online(self, pc_id: str, online: bool) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE pcs SET online = ?, watching_by = CASE WHEN ? = 0 THEN NULL ELSE watching_by END WHERE pc_id = ?", (int(online), int(online), pc_id))

    def set_pc_field(self, pc_id: str, **fields: Any) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [pc_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE pcs SET {cols} WHERE pc_id = ?", vals)

    def start_session(
        self,
        pc_id: str,
        student_name: str,
        student_no: str,
        class_name: str,
        operator_username: str,
        duration_minutes: int = 40,
        unlimited: bool = False,
        student_id: Optional[int] = None,
        notes: str = "",
    ) -> Dict[str, Any]:
        now_dt = datetime.now().astimezone()
        now = now_dt.isoformat(timespec="seconds")
        duration_sec = 0 if unlimited else max(60, int(duration_minutes) * 60)
        ends_at = None if unlimited else (now_dt + timedelta(seconds=duration_sec)).isoformat(timespec="seconds")

        with self.connect() as conn:
            # Close any stale open session on this PC and expire pending session-scoped requests
            conn.execute(
                "UPDATE sessions SET status = 'ended', ended_at = ? WHERE pc_id = ? AND status IN ('active', 'paused', 'expired_locked')",
                (now, pc_id),
            )
            conn.execute(
                "UPDATE notifications SET status = 'dismissed', resolved_by = 'system', resolved_at = ? WHERE pc_id = ? AND status = 'pending' AND type IN ('extend_request', 'usb_write_request')",
                (now, pc_id),
            )
            cur = conn.execute(
                """
                INSERT INTO sessions (
                    pc_id, student_id, student_no, student_name, class_name,
                    operator_username, status, unlimited, duration_seconds,
                    remaining_seconds, started_at, ends_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?)
                """,
                (
                    pc_id,
                    student_id,
                    student_no.strip(),
                    student_name.strip(),
                    class_name.strip().upper(),
                    operator_username,
                    int(unlimited),
                    duration_sec,
                    duration_sec,
                    now,
                    ends_at,
                    notes.strip(),
                ),
            )
            conn.execute("UPDATE pcs SET locked = 0, usb_write_enabled = 0, usb_write_until = NULL WHERE pc_id = ?", (pc_id,))
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def extend_session(self, pc_id: str, add_minutes: int) -> Optional[Dict[str, Any]]:
        sess = self.get_active_session_for_pc(pc_id)
        if not sess:
            return None
        add_sec = max(60, int(add_minutes) * 60)
        new_rem = int(sess["remaining_seconds"]) + add_sec
        new_dur = int(sess["duration_seconds"]) + add_sec
        new_status = "active" if sess["status"] == "expired_locked" else sess["status"]
        ends_at = (datetime.now().astimezone() + timedelta(seconds=new_rem)).isoformat(timespec="seconds") if not sess["unlimited"] else None
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET remaining_seconds = ?, duration_seconds = ?, status = ?, ends_at = ?,
                    warned_5m = CASE WHEN ? > 300 THEN 0 ELSE warned_5m END,
                    warned_1m = CASE WHEN ? > 60 THEN 0 ELSE warned_1m END
                WHERE id = ?
                """,
                (new_rem, new_dur, new_status, ends_at, new_rem, new_rem, sess["id"]),
            )
            if new_status == "active":
                conn.execute("UPDATE pcs SET locked = 0 WHERE pc_id = ?", (pc_id,))
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (sess["id"],)).fetchone()
            return dict(row)

    def toggle_pause_session(self, pc_id: str) -> Optional[Dict[str, Any]]:
        sess = self.get_active_session_for_pc(pc_id)
        if not sess or sess["status"] == "expired_locked":
            return None
        new_status = "paused" if sess["status"] == "active" else "active"
        ends_at = (
            (datetime.now().astimezone() + timedelta(seconds=int(sess["remaining_seconds"]))).isoformat(timespec="seconds")
            if new_status == "active" and not sess["unlimited"]
            else None
        )
        with self.connect() as conn:
            conn.execute("UPDATE sessions SET status = ?, ends_at = ? WHERE id = ?", (new_status, ends_at, sess["id"]))
            conn.execute("UPDATE pcs SET locked = ? WHERE pc_id = ?", (1 if new_status == "paused" else 0, pc_id))
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (sess["id"],)).fetchone()
            return dict(row)

    def move_session(self, source_pc_id: str, target_pc_id: str) -> Optional[Dict[str, Any]]:
        sess = self.get_active_session_for_pc(source_pc_id)
        if not sess:
            return None
        target_sess = self.get_active_session_for_pc(target_pc_id)
        if target_sess:
            raise ValueError(f"{target_pc_id} şu anda kullanımda")
        now = now_iso()
        with self.connect() as conn:
            conn.execute("UPDATE sessions SET pc_id = ? WHERE id = ?", (target_pc_id, sess["id"]))
            conn.execute(
                "UPDATE notifications SET status = 'dismissed', resolved_by = 'system', resolved_at = ? WHERE pc_id = ? AND status = 'pending' AND type IN ('extend_request', 'usb_write_request')",
                (now, source_pc_id),
            )
            conn.execute("UPDATE pcs SET locked = 1, usb_write_enabled = 0, usb_write_until = NULL WHERE pc_id = ?", (source_pc_id,))
            conn.execute("UPDATE pcs SET locked = ? WHERE pc_id = ?", (0 if sess["status"] == "active" else 1, target_pc_id))
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (sess["id"],)).fetchone()
            return dict(row)

    def end_session(self, pc_id: str) -> Optional[Dict[str, Any]]:
        sess = self.get_active_session_for_pc(pc_id)
        now = now_iso()
        with self.connect() as conn:
            conn.execute("UPDATE pcs SET locked = 1, usb_write_enabled = 0, usb_write_until = NULL, watching_by = NULL WHERE pc_id = ?", (pc_id,))
            conn.execute(
                "UPDATE notifications SET status = 'dismissed', resolved_by = 'system', resolved_at = ? WHERE pc_id = ? AND status = 'pending' AND type IN ('extend_request', 'usb_write_request')",
                (now, pc_id),
            )
            if not sess:
                return None
            conn.execute("UPDATE sessions SET status = 'ended', ended_at = ? WHERE id = ?", (now, sess["id"]))
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (sess["id"],)).fetchone()
            return dict(row)

    def tick_active_sessions(self) -> Dict[str, List[Dict[str, Any]]]:
        """Decrement active timed sessions by 1 second; return events to dispatch."""
        events: Dict[str, List[Dict[str, Any]]] = {"warn_5m": [], "warn_1m": [], "expired": [], "usb_expired": []}
        now = now_iso()
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM sessions WHERE status = 'active' AND unlimited = 0").fetchall()
            for r in rows:
                rem = max(0, int(r["remaining_seconds"]) - 1)
                if rem == 0:
                    conn.execute("UPDATE sessions SET remaining_seconds = 0, status = 'expired_locked' WHERE id = ?", (r["id"],))
                    conn.execute("UPDATE pcs SET locked = 1 WHERE pc_id = ?", (r["pc_id"],))
                    events["expired"].append(dict(r))
                else:
                    w5 = int(r["warned_5m"])
                    w1 = int(r["warned_1m"])
                    if rem <= 300 and not w5:
                        w5 = 1
                        events["warn_5m"].append(dict(r))
                    if rem <= 60 and not w1:
                        w1 = 1
                        events["warn_1m"].append(dict(r))
                    conn.execute(
                        "UPDATE sessions SET remaining_seconds = ?, warned_5m = ?, warned_1m = ? WHERE id = ?",
                        (rem, w5, w1, r["id"]),
                    )

            # Check USB temporary write grants
            usb_rows = conn.execute(
                "SELECT pc_id FROM pcs WHERE usb_write_enabled = 1 AND usb_write_until IS NOT NULL AND usb_write_until <= ?",
                (now,),
            ).fetchall()
            for ur in usb_rows:
                conn.execute("UPDATE pcs SET usb_write_enabled = 0, usb_write_until = NULL WHERE pc_id = ?", (ur["pc_id"],))
                events["usb_expired"].append({"pc_id": ur["pc_id"]})
        return events

    # ---------- Notifications & Audit Logs ----------
    def create_notification(
        self,
        pc_id: str,
        notif_type: str,
        title: str,
        detail: str = "",
        severity: str = "info",
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO notifications (pc_id, type, severity, title, detail, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (pc_id, notif_type, severity, title, detail, json.dumps(payload or {}, ensure_ascii=False), now),
            )
            row = conn.execute("SELECT * FROM notifications WHERE id = ?", (cur.lastrowid,)).fetchone()
            item = dict(row)
            item["payload"] = json.loads(item.pop("payload_json", "{}"))
            return item

    def list_notifications(self, status_filter: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            if status_filter:
                rows = conn.execute(
                    "SELECT * FROM notifications WHERE status = ? ORDER BY id DESC LIMIT ?", (status_filter, limit)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["payload"] = json.loads(d.pop("payload_json", "{}"))
                result.append(d)
            return result

    def resolve_notification(self, notif_id: int, status: str, operator_username: str) -> Optional[Dict[str, Any]]:
        now = now_iso()
        with self.connect() as conn:
            conn.execute(
                "UPDATE notifications SET status = ?, resolved_by = ?, resolved_at = ? WHERE id = ?",
                (status, operator_username, now, notif_id),
            )
            row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notif_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["payload"] = json.loads(d.pop("payload_json", "{}"))
            return d

    def add_log(
        self,
        event_type: str,
        message: str,
        pc_id: str = "",
        operator_username: str = "system",
        student_name: str = "",
        severity: str = "info",
        meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_logs (event_type, severity, pc_id, operator_username, student_name, message, meta_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (event_type, severity, pc_id, operator_username, student_name, message, json.dumps(meta or {}, ensure_ascii=False), now),
            )
            row = conn.execute("SELECT * FROM audit_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
            d = dict(row)
            d["meta"] = json.loads(d.pop("meta_json", "{}"))
            return d

    def list_logs(self, severity: str = "", event_type: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            sql = "SELECT * FROM audit_logs WHERE 1=1"
            params: List[Any] = []
            if severity:
                sql += " AND severity = ?"
                params.append(severity)
            if event_type:
                sql += " AND event_type = ?"
                params.append(event_type)
            sql += " ORDER BY id DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["meta"] = json.loads(d.pop("meta_json", "{}"))
                out.append(d)
            return out

    def list_sessions_history(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
