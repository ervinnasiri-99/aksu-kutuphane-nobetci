from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .auth import hash_password, verify_password
from .config import DATABASE_URL, DB_PATH, DEFAULT_ADMIN_PASSWORD, DEFAULT_DUTY_PASSWORD, DEFAULT_PC_COUNT, SCHOOL_NAME


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


_PG_ID_TABLES = ("operators", "students", "sessions", "notifications", "audit_logs", "keepalive_pings", "student_vault_files")

VAULT_ALLOWED_FOLDERS = ("Desktop", "Documents", "Downloads")
VAULT_BLOCKED_EXTS = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".scr", ".com", ".tmp", ".lnk"}
VAULT_MAX_FILE_BYTES = 15 * 1024 * 1024
VAULT_MAX_TOTAL_BYTES = 50 * 1024 * 1024


def _translate_sql_for_pg(sql: str) -> tuple[str, bool]:
    # Replace SQLite '?' placeholders with psycopg '%s' (outside string literals)
    out: List[str] = []
    in_quote = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < len(sql) and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    translated = "".join(out)
    stripped = translated.lstrip()
    upper = stripped.upper()
    needs_id = False
    if upper.startswith("INSERT INTO ") and "RETURNING" not in upper:
        for tbl in _PG_ID_TABLES:
            if upper.startswith(f"INSERT INTO {tbl.upper()} ") or upper.startswith(f"INSERT INTO {tbl.upper()}("):
                translated = translated.rstrip().rstrip(";") + " RETURNING id"
                needs_id = True
                break
    return translated, needs_id


class _PgCursorWrapper:
    def __init__(self, cur: Any, lastrowid: Optional[int] = None) -> None:
        self._cur = cur
        self.lastrowid = lastrowid
        self.rowcount = cur.rowcount

    def fetchone(self) -> Any:
        return self._cur.fetchone()

    def fetchall(self) -> List[Any]:
        return self._cur.fetchall()


class _PgConnWrapper:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def execute(self, sql: str, params: Any = None) -> _PgCursorWrapper:
        translated, needs_id = _translate_sql_for_pg(sql)
        cur = self._conn.cursor()
        cur.execute(translated, tuple(params) if params is not None else None)
        lastrowid = None
        if needs_id:
            row = cur.fetchone()
            if row is not None:
                lastrowid = row["id"] if isinstance(row, dict) else row[0]
        return _PgCursorWrapper(cur, lastrowid=lastrowid)


class Database:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.database_url = "" if path is not None else DATABASE_URL
        self.is_postgres = self.database_url.startswith(("postgres://", "postgresql://"))
        self.path = Path(path or DB_PATH)
        self._pg_lock = threading.RLock()
        self._pg_conn: Any = None
        self._pg_last_used: float = 0.0
        if not self.is_postgres:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_defaults()

    def _get_pg_conn(self) -> Any:
        import time
        import psycopg
        from psycopg.rows import dict_row

        now_m = time.monotonic()
        if self._pg_conn is not None:
            broken = getattr(self._pg_conn, "closed", True) or getattr(self._pg_conn, "broken", False)
            stale = (now_m - self._pg_last_used) > 25.0
            if not broken and not stale:
                return self._pg_conn
            try:
                self._pg_conn.close()
            except Exception:
                pass
            self._pg_conn = None

        self._pg_conn = psycopg.connect(
            self.database_url,
            row_factory=dict_row,
            prepare_threshold=None,
            connect_timeout=6,
            keepalives=1,
            keepalives_idle=15,
            keepalives_interval=5,
            keepalives_count=3,
            options="-c statement_timeout=8000",
        )
        self._pg_last_used = now_m
        return self._pg_conn

    @contextmanager
    def connect(self) -> Iterator[Any]:
        if self.is_postgres:
            import time
            with self._pg_lock:
                conn = self._get_pg_conn()
                try:
                    yield _PgConnWrapper(conn)
                    conn.commit()
                    self._pg_last_used = time.monotonic()
                except Exception:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                    try:
                        conn.close()
                    except Exception:
                        pass
                    self._pg_conn = None
                    raise
            return

        conn = sqlite3.connect(str(self.path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        if self.is_postgres:
            # Managed via Supabase migrations; ensure keepalive table exists if needed
            return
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
                    password_hash TEXT,
                    password_updated_at TEXT,
                    setup_code_hash TEXT,
                    setup_code_expires TEXT,
                    failed_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until TEXT,
                    vault_used_bytes INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS student_vault_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                    folder TEXT NOT NULL CHECK(folder IN ('Desktop', 'Documents', 'Downloads')),
                    rel_path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    sha256 TEXT NOT NULL DEFAULT '',
                    content BLOB NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(student_id, folder, rel_path)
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
                    auth_method TEXT NOT NULL DEFAULT 'password',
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

                CREATE TABLE IF NOT EXISTS keepalive_pings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL DEFAULT 'vercel-schedule',
                    note TEXT NOT NULL DEFAULT 'daily keepalive',
                    pinged_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS handover_checklists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operator_username TEXT NOT NULL,
                    operator_name TEXT NOT NULL DEFAULT '',
                    peripherals_ok INTEGER NOT NULL DEFAULT 1,
                    maintenance_marked INTEGER NOT NULL DEFAULT 1,
                    cleanup_done INTEGER NOT NULL DEFAULT 1,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS waitlist (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_no TEXT NOT NULL DEFAULT '',
                    student_name TEXT NOT NULL,
                    class_name TEXT NOT NULL DEFAULT '',
                    requested_minutes INTEGER NOT NULL DEFAULT 40,
                    added_by TEXT NOT NULL DEFAULT 'nobetci',
                    created_at TEXT NOT NULL
                );
                """
            )
            # Safe additive migrations for existing SQLite databases
            for alter_sql in (
                "ALTER TABLE sessions ADD COLUMN auth_method TEXT NOT NULL DEFAULT 'password'",
                "ALTER TABLE students ADD COLUMN setup_code_hash TEXT",
                "ALTER TABLE students ADD COLUMN setup_code_expires TEXT",
                "ALTER TABLE students ADD COLUMN banned_until TEXT",
                "ALTER TABLE students ADD COLUMN ban_reason TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE students ADD COLUMN tamper_strikes INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE pcs ADD COLUMN maintenance INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE pcs ADD COLUMN maintenance_note TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE operators ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1",
            ):
                try:
                    conn.execute(alter_sql)
                except Exception:
                    pass

    def _seed_defaults(self) -> None:
        with self.connect() as conn:
            # Default 8 student PCs
            for i in range(1, DEFAULT_PC_COUNT + 1):
                pc_id = f"PC-{i:02d}"
                conn.execute(
                    "INSERT INTO pcs (pc_id, label) VALUES (?, ?) ON CONFLICT (pc_id) DO NOTHING",
                    (pc_id, pc_id),
                )

            # Default operators (Admin Teacher + Duty Student)
            row = conn.execute("SELECT COUNT(*) AS cnt FROM operators").fetchone()
            op_count = row["cnt"] if isinstance(row, dict) else row[0]
            if op_count == 0:
                now = now_iso()
                conn.execute(
                    "INSERT INTO operators (username, full_name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    ("ogretmen", "Kütüphane Öğretmeni", "admin", hash_password(DEFAULT_ADMIN_PASSWORD), now),
                )
                conn.execute(
                    "INSERT INTO operators (username, full_name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    ("nobetci", "Nöbetçi Öğrenci", "duty", hash_password(DEFAULT_DUTY_PASSWORD), now),
                )
            elif os.environ.get("AKSU_ADMIN_PASSWORD"):
                conn.execute(
                    "UPDATE operators SET password_hash = ? WHERE username = 'ogretmen'",
                    (hash_password(os.environ["AKSU_ADMIN_PASSWORD"]),),
                )

            # Default settings
            defaults = {
                "school_name": SCHOOL_NAME,
                "emergency_pin": "2026",
                "emergency_pin_hash": hash_password("2026"),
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
                "school_announcement": "",
                "tamper_exempt_tools": [],
                "bell_schedule": {
                    "mon_tue": [
                        {"label": "1. Ders", "time": "08:15"},
                        {"label": "1. Teneffüs", "time": "08:55"},
                        {"label": "2. Ders", "time": "09:05"},
                        {"label": "2. Teneffüs", "time": "09:45"},
                        {"label": "3. Ders", "time": "09:55"},
                        {"label": "3. Teneffüs", "time": "10:35"},
                        {"label": "4. Ders", "time": "10:45"},
                        {"label": "4. Teneffüs", "time": "11:25"},
                        {"label": "5. Ders", "time": "11:35"},
                        {"label": "Öğle Arası", "time": "12:15"},
                        {"label": "6. Ders", "time": "13:00"},
                        {"label": "6. Teneffüs", "time": "13:40"},
                        {"label": "7. Ders", "time": "13:50"},
                        {"label": "7. Teneffüs", "time": "14:30"},
                        {"label": "8. Ders", "time": "14:40"},
                        {"label": "8. Teneffüs", "time": "15:20"},
                        {"label": "9. Ders", "time": "15:30"},
                        {"label": "9. Teneffüs", "time": "16:10"},
                        {"label": "10. Ders", "time": "16:20"},
                        {"label": "Çıkış Zili", "time": "17:00"},
                    ],
                    "weekdays": [
                        {"label": "1. Ders", "time": "08:15"},
                        {"label": "1. Teneffüs", "time": "08:55"},
                        {"label": "2. Ders", "time": "09:05"},
                        {"label": "2. Teneffüs", "time": "09:45"},
                        {"label": "3. Ders", "time": "09:55"},
                        {"label": "3. Teneffüs", "time": "10:35"},
                        {"label": "4. Ders", "time": "10:45"},
                        {"label": "4. Teneffüs", "time": "11:25"},
                        {"label": "5. Ders", "time": "11:35"},
                        {"label": "Öğle Arası", "time": "12:15"},
                        {"label": "6. Ders", "time": "13:00"},
                        {"label": "6. Teneffüs", "time": "13:40"},
                        {"label": "7. Ders", "time": "13:50"},
                        {"label": "7. Teneffüs", "time": "14:30"},
                        {"label": "8. Ders", "time": "14:40"},
                        {"label": "8. Teneffüs", "time": "15:20"},
                        {"label": "9. Ders", "time": "15:30"},
                        {"label": "Çıkış Zili", "time": "16:10"},
                    ],
                    "friday": [
                        {"label": "1. Ders", "time": "08:15"},
                        {"label": "1. Teneffüs", "time": "08:55"},
                        {"label": "2. Ders", "time": "09:05"},
                        {"label": "2. Teneffüs", "time": "09:45"},
                        {"label": "3. Ders", "time": "09:50"},
                        {"label": "3. Teneffüs", "time": "10:30"},
                        {"label": "4. Ders", "time": "10:35"},
                        {"label": "4. Teneffüs", "time": "11:15"},
                        {"label": "5. Ders", "time": "11:20"},
                        {"label": "5. Teneffüs", "time": "12:00"},
                        {"label": "6. Ders", "time": "12:05"},
                        {"label": "Öğle Arası (Cuma)", "time": "12:45"},
                        {"label": "7. Ders", "time": "13:50"},
                        {"label": "7. Teneffüs", "time": "14:30"},
                        {"label": "8. Ders", "time": "14:40"},
                        {"label": "8. Teneffüs", "time": "15:20"},
                        {"label": "9. Ders", "time": "15:30"},
                        {"label": "Çıkış Zili", "time": "16:10"},
                    ],
                },
            }
            for k, v in defaults.items():
                conn.execute(
                    "INSERT INTO settings (key, value_json) VALUES (?, ?) ON CONFLICT (key) DO NOTHING",
                    (k, json.dumps(v, ensure_ascii=False)),
                )

    def record_keepalive(self, source: str = "vercel-schedule", note: str = "daily keepalive") -> Dict[str, Any]:
        now = now_iso()
        with self.connect() as conn:
            if self.is_postgres:
                cur = conn.execute(
                    "INSERT INTO keepalive_pings (source, note) VALUES (?, ?)",
                    (source, note),
                )
                conn.execute(
                    "DELETE FROM keepalive_pings WHERE id NOT IN (SELECT id FROM keepalive_pings ORDER BY id DESC LIMIT 60)"
                )
                cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM keepalive_pings").fetchone()
            else:
                cur = conn.execute(
                    "INSERT INTO keepalive_pings (source, note, pinged_at) VALUES (?, ?, ?)",
                    (source, note, now),
                )
                conn.execute(
                    "DELETE FROM keepalive_pings WHERE id NOT IN (SELECT id FROM keepalive_pings ORDER BY id DESC LIMIT 60)"
                )
                cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM keepalive_pings").fetchone()
            total = cnt_row["cnt"] if isinstance(cnt_row, dict) else cnt_row[0]
            return {"id": cur.lastrowid, "source": source, "note": note, "pinged_at": now, "retained_rows": total}

    # ---------- Settings ----------
    def get_settings(self) -> Dict[str, Any]:
        with self.connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
            data = {r["key"]: json.loads(r["value_json"]) for r in rows}
            if data.get("emergency_pin") and not data.get("emergency_pin_hash"):
                pin_hash = hash_password(str(data["emergency_pin"]).strip())
                conn.execute(
                    "INSERT INTO settings (key, value_json) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                    ("emergency_pin_hash", json.dumps(pin_hash, ensure_ascii=False)),
                )
                data["emergency_pin_hash"] = pin_hash
            return data

    def update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        clean_updates = dict(updates)
        clean_updates.pop("emergency_pin_hash", None)
        if "emergency_pin" in clean_updates:
            pin_val = str(clean_updates["emergency_pin"] or "").strip()
            clean_updates["emergency_pin"] = pin_val
            if pin_val:
                clean_updates["emergency_pin_hash"] = hash_password(pin_val)
        with self.connect() as conn:
            for k, v in clean_updates.items():
                conn.execute(
                    "INSERT INTO settings (key, value_json) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                    (k, json.dumps(v, ensure_ascii=False)),
                )
        return self.get_settings()

    # ---------- Daily Duty Training ----------
    def get_training_status_today(self, operator_username: str) -> Dict[str, Any]:
        today = now_iso()[:10]
        with self.connect() as conn:
            row = conn.execute(
                """SELECT created_at FROM audit_logs
                   WHERE event_type = 'duty_training_completed'
                     AND operator_username = ?
                     AND created_at LIKE ?
                   ORDER BY id DESC LIMIT 1""",
                (operator_username, f"{today}%"),
            ).fetchone()
            return {
                "date": today,
                "completed_today": bool(row),
                "completed_at": row["created_at"] if row else None,
            }

    def record_training_completed(self, operator_username: str, full_name: str = "") -> Dict[str, Any]:
        who = full_name.strip() or operator_username
        self.add_log(
            "duty_training_completed",
            f"{who} ({operator_username}) günlük zorunlu nöbetçi eğitimini tamamladı",
            operator_username=operator_username,
            severity="info",
        )
        return self.get_training_status_today(operator_username)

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

    def set_operator_password(self, operator_id: int, new_password: str) -> Optional[Dict[str, Any]]:
        pw = (new_password or "").strip()
        if len(pw) < 4:
            raise ValueError("Şifre en az 4 karakter olmalıdır.")
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE operators SET password_hash = ?, token_version = COALESCE(token_version, 1) + 1 WHERE id = ?",
                (hash_password(pw), operator_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT id, username, full_name, role, active, token_version, created_at FROM operators WHERE id = ?",
                (operator_id,),
            ).fetchone()
            return dict(row) if row else None

    def set_operator_password_by_username(self, username: str, new_password: str) -> Optional[Dict[str, Any]]:
        op = self.get_operator_by_username(username.strip().lower())
        if not op:
            return None
        return self.set_operator_password(int(op["id"]), new_password)

    # ---------- Students ----------
    @staticmethod
    def _is_ban_active(banned_until: Any) -> bool:
        if not banned_until:
            return False
        now_dt = datetime.now().astimezone()
        try:
            dt = banned_until if isinstance(banned_until, datetime) else datetime.fromisoformat(str(banned_until))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=now_dt.tzinfo)
            return dt > now_dt
        except ValueError:
            return False

    @classmethod
    def _public_student(cls, row: Any) -> Dict[str, Any]:
        d = dict(row)
        d["has_password"] = bool(d.pop("password_hash", None))
        d.pop("setup_code_hash", None)
        d["vault_used_bytes"] = int(d.get("vault_used_bytes") or 0)
        d["tamper_strikes"] = int(d.get("tamper_strikes") or 0)
        d["banned_until"] = d.get("banned_until") or ""
        d["ban_reason"] = d.get("ban_reason") or ""
        d["is_banned"] = cls._is_ban_active(d["banned_until"])
        return d

    def search_students(self, query: str = "", class_name: str = "", limit: int = 100) -> List[Dict[str, Any]]:
        q = f"%{query.strip()}%"
        with self.connect() as conn:
            sql = "SELECT id, student_no, full_name, class_name, password_hash, password_updated_at, vault_used_bytes, banned_until, ban_reason, tamper_strikes, created_at FROM students WHERE 1=1"
            params: List[Any] = []
            if query.strip():
                sql += " AND (student_no LIKE ? OR LOWER(full_name) LIKE LOWER(?) OR LOWER(class_name) LIKE LOWER(?))"
                params.extend([q, q, q])
            if class_name.strip():
                sql += " AND class_name = ?"
                params.append(class_name.strip())
            sql += " ORDER BY class_name, full_name LIMIT ?"
            params.append(limit)
            return [self._public_student(r) for r in conn.execute(sql, params).fetchall()]

    def get_student_by_no(self, student_no: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (student_no.strip(),)).fetchone()
            return dict(row) if row else None

    def upsert_student(self, student_no: str, full_name: str, class_name: str, password: str = "") -> Dict[str, Any]:
        now = now_iso()
        s_no = student_no.strip()
        f_name = " ".join(full_name.strip().split())
        c_name = class_name.strip().upper()
        pw = (password or "").strip()
        pw_hash = hash_password(pw) if pw else None
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO students (student_no, full_name, class_name, password_hash, password_updated_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(student_no) DO UPDATE SET
                    full_name = CASE WHEN excluded.full_name != '' THEN excluded.full_name ELSE students.full_name END,
                    class_name = CASE WHEN excluded.class_name != '' THEN excluded.class_name ELSE students.class_name END,
                    password_hash = COALESCE(excluded.password_hash, students.password_hash),
                    password_updated_at = COALESCE(excluded.password_updated_at, students.password_updated_at),
                    failed_attempts = CASE WHEN excluded.password_hash IS NOT NULL THEN 0 ELSE students.failed_attempts END,
                    locked_until = CASE WHEN excluded.password_hash IS NOT NULL THEN NULL ELSE students.locked_until END
                """,
                (s_no, f_name, c_name, pw_hash, now if pw_hash else None, now),
            )
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (s_no,)).fetchone()
            return self._public_student(row)

    def set_student_password(self, student_no: str, password: str) -> Optional[Dict[str, Any]]:
        pw = (password or "").strip()
        if len(pw) < 4:
            raise ValueError("Şifre en az 4 karakter olmalıdır.")
        now = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE students SET password_hash = ?, password_updated_at = ?, setup_code_hash = NULL, setup_code_expires = NULL, failed_attempts = 0, locked_until = NULL WHERE student_no = ?",
                (hash_password(pw), now, student_no.strip()),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (student_no.strip(),)).fetchone()
            return self._public_student(row)

    def create_student_setup_code(self, student_no: str, ttl_minutes: int = 15) -> Optional[tuple[Dict[str, Any], str]]:
        import secrets
        s_no = (student_no or "").strip()
        student = self.get_student_by_no(s_no)
        if not student:
            return None
        code = str(secrets.randbelow(900000) + 100000)
        expires = (datetime.now().astimezone() + timedelta(minutes=ttl_minutes)).isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute(
                "UPDATE students SET setup_code_hash = ?, setup_code_expires = ?, failed_attempts = 0, locked_until = NULL WHERE student_no = ?",
                (hash_password(code), expires, s_no),
            )
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (s_no,)).fetchone()
            return self._public_student(row), code

    def redeem_student_setup_code(self, student_no: str, code: str, new_password: str) -> tuple[Optional[Dict[str, Any]], str]:
        s_no = (student_no or "").strip()
        c = (code or "").strip()
        pw = (new_password or "").strip()
        if not s_no or not c or len(pw) < 4:
            return None, "Okul no, 6 haneli kurulum kodu ve en az 4 karakterli yeni şifre gereklidir."
        student = self.get_student_by_no(s_no)
        if not student:
            return None, "Okul numarası sistemde kayıtlı değil."
        stored_hash = student.get("setup_code_hash")
        expires = student.get("setup_code_expires")
        if not stored_hash or not expires:
            return None, "Bu okul numarası için aktif kurulum kodu yok. Nöbetçiden yeni kod isteyin."
        now_dt = datetime.now().astimezone()
        try:
            exp_dt = expires if isinstance(expires, datetime) else datetime.fromisoformat(str(expires))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=now_dt.tzinfo)
            if exp_dt < now_dt:
                return None, "Kurulum kodunun 15 dakikalık süresi dolmuş. Nöbetçiden yeni kod isteyin."
        except ValueError:
            return None, "Geçersiz kurulum kodu süresi."
        if not verify_password(c, stored_hash):
            return None, "Kurulum kodu hatalı."
        updated = self.set_student_password(s_no, pw)
        return updated, ""

    def ban_student(self, student_no: str, days: int = 3, reason: str = "Kütüphane kural ihlali") -> Optional[Dict[str, Any]]:
        s_no = (student_no or "").strip()
        until = (datetime.now().astimezone() + timedelta(days=max(1, int(days)))).isoformat(timespec="seconds")
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE students SET banned_until = ?, ban_reason = ? WHERE student_no = ?",
                (until, (reason or "Kütüphane kural ihlali").strip(), s_no),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (s_no,)).fetchone()
            return self._public_student(row)

    def unban_student(self, student_no: str) -> Optional[Dict[str, Any]]:
        s_no = (student_no or "").strip()
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE students SET banned_until = NULL, ban_reason = '', tamper_strikes = 0 WHERE student_no = ?",
                (s_no,),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM students WHERE student_no = ?", (s_no,)).fetchone()
            return self._public_student(row)

    def record_tamper_strike(self, student_no: str, reason: str = "Anti-Tamper ihlali") -> tuple[int, bool]:
        """Increment student's tamper_strikes; auto-ban for 3 days on 3rd strike."""
        s_no = (student_no or "").strip()
        if not s_no:
            return 0, False
        st = self.get_student_by_no(s_no)
        if not st:
            return 0, False
        strikes = int(st.get("tamper_strikes") or 0) + 1
        auto_banned = strikes >= 3
        with self.connect() as conn:
            if auto_banned:
                until = (datetime.now().astimezone() + timedelta(days=3)).isoformat(timespec="seconds")
                conn.execute(
                    "UPDATE students SET tamper_strikes = ?, banned_until = ?, ban_reason = ? WHERE student_no = ?",
                    (strikes, until, f"3 kez Anti-Tamper ihlali ({reason})", s_no),
                )
            else:
                conn.execute("UPDATE students SET tamper_strikes = ? WHERE student_no = ?", (strikes, s_no))
        return strikes, auto_banned

    def set_pc_maintenance(self, pc_id: str, maintenance: bool, note: str = "") -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE pcs SET maintenance = ?, maintenance_note = ? WHERE pc_id = ?",
                (1 if maintenance else 0, (note or "").strip() if maintenance else "", pc_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_pc(pc_id)

    def create_handover_checklist(
        self,
        operator_username: str,
        operator_name: str,
        peripherals_ok: bool,
        maintenance_marked: bool,
        cleanup_done: bool,
        notes: str = "",
    ) -> Dict[str, Any]:
        now = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """INSERT INTO handover_checklists
                   (operator_username, operator_name, peripherals_ok, maintenance_marked, cleanup_done, notes, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    operator_username,
                    operator_name,
                    1 if peripherals_ok else 0,
                    1 if maintenance_marked else 0,
                    1 if cleanup_done else 0,
                    (notes or "").strip(),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM handover_checklists WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_handover_checklists(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM handover_checklists ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def list_waitlist(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM waitlist ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def add_waitlist(
        self,
        student_name: str,
        student_no: str = "",
        class_name: str = "",
        requested_minutes: int = 40,
        added_by: str = "nobetci",
    ) -> Dict[str, Any]:
        now = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO waitlist (student_no, student_name, class_name, requested_minutes, added_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (student_no.strip(), student_name.strip(), class_name.strip(), max(10, int(requested_minutes or 40)), added_by, now),
            )
            row = conn.execute("SELECT * FROM waitlist WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def remove_waitlist(self, entry_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM waitlist WHERE id = ?", (entry_id,))
            return cur.rowcount > 0

    def get_last_ended_session_for_student(self, student_no: str, exclude_session_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        s_no = (student_no or "").strip()
        if not s_no:
            return None
        with self.connect() as conn:
            if exclude_session_id is not None:
                row = conn.execute(
                    "SELECT pc_id, started_at, auth_method FROM sessions WHERE student_no = ? AND id != ? ORDER BY id DESC LIMIT 1",
                    (s_no, exclude_session_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT pc_id, started_at, auth_method FROM sessions WHERE student_no = ? ORDER BY id DESC LIMIT 1",
                    (s_no,),
                ).fetchone()
            return dict(row) if row else None

    def verify_student_credentials(self, student_no: str, password: str) -> tuple[Optional[Dict[str, Any]], str]:
        s_no = (student_no or "").strip()
        pw = (password or "").strip()
        if not s_no or not pw:
            return None, "Okul numarası ve şifre zorunludur."
        student = self.get_student_by_no(s_no)
        if not student:
            return None, "Okul numarası sistemde kayıtlı değil."
        if self._is_ban_active(student.get("banned_until")):
            until_str = str(student.get("banned_until") or "")[:16].replace("T", " ")
            reason = str(student.get("ban_reason") or "Kütüphane kural ihlali")
            return None, f"Kütüphane erişiminiz {until_str} tarihine kadar yasaklıdır. Gerekçe: {reason}"
        if not student.get("password_hash"):
            return None, "Bu okul numarası için şifre tanımlanmamış. Lütfen kütüphane formundan şifrenizi kaydedin."
        locked_until = student.get("locked_until")
        now_dt = datetime.now().astimezone()
        if locked_until:
            try:
                lu_dt = locked_until if isinstance(locked_until, datetime) else datetime.fromisoformat(str(locked_until))
                if lu_dt.tzinfo is None:
                    lu_dt = lu_dt.replace(tzinfo=now_dt.tzinfo)
                if lu_dt > now_dt:
                    return None, "Çok fazla hatalı deneme. 5 dakika sonra tekrar deneyin."
            except ValueError:
                pass
        if not verify_password(pw, student["password_hash"]):
            fails = int(student.get("failed_attempts") or 0) + 1
            lock_str = None
            if fails >= 5:
                lock_str = (now_dt + timedelta(minutes=5)).isoformat(timespec="seconds")
                fails = 0
            with self.connect() as conn:
                conn.execute(
                    "UPDATE students SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                    (fails, lock_str, student["id"]),
                )
            return None, "Okul numarası veya şifre hatalı."
        if int(student.get("failed_attempts") or 0) > 0 or locked_until:
            with self.connect() as conn:
                conn.execute("UPDATE students SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (student["id"],))
        return self._public_student(student), ""

    def bulk_upsert_students(self, items: List[Dict[str, str]]) -> Dict[str, int]:
        added = 0
        updated = 0
        passwords_set = 0
        now = now_iso()
        with self.connect() as conn:
            for item in items:
                s_no = item["student_no"].strip()
                f_name = " ".join((item.get("full_name") or "").strip().split())
                c_name = (item.get("class_name") or "").strip().upper()
                pw = (item.get("password") or "").strip()
                pw_hash = hash_password(pw) if len(pw) >= 4 else None
                exists = conn.execute("SELECT id, full_name, class_name FROM students WHERE student_no = ?", (s_no,)).fetchone()
                if exists:
                    new_name = f_name or exists["full_name"]
                    new_cls = c_name or exists["class_name"]
                    if pw_hash:
                        conn.execute(
                            "UPDATE students SET full_name = ?, class_name = ?, password_hash = ?, password_updated_at = ?, failed_attempts = 0, locked_until = NULL WHERE student_no = ?",
                            (new_name, new_cls, pw_hash, now, s_no),
                        )
                        passwords_set += 1
                    else:
                        conn.execute(
                            "UPDATE students SET full_name = ?, class_name = ? WHERE student_no = ?",
                            (new_name, new_cls, s_no),
                        )
                    updated += 1
                else:
                    if not f_name:
                        continue
                    conn.execute(
                        "INSERT INTO students (student_no, full_name, class_name, password_hash, password_updated_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (s_no, f_name, c_name, pw_hash, now if pw_hash else None, now),
                    )
                    if pw_hash:
                        passwords_set += 1
                    added += 1
        return {"added": added, "updated": updated, "passwords_set": passwords_set, "total": added + updated}

    # ---------- Student Profile Vault ----------
    @staticmethod
    def _validate_vault_path(folder: str, rel_path: str) -> tuple[str, str]:
        fld = (folder or "").strip()
        if fld not in VAULT_ALLOWED_FOLDERS:
            raise ValueError("Geçersiz profil klasörü.")
        clean_rel = (rel_path or "").replace("\\", "/").strip("/")
        if not clean_rel or ".." in clean_rel.split("/") or clean_rel.startswith("."):
            raise ValueError("Geçersiz dosya yolu.")
        ext = Path(clean_rel).suffix.lower()
        if ext in VAULT_BLOCKED_EXTS:
            raise ValueError(f"Bu dosya türü ({ext}) profil kasasına yüklenemez.")
        return fld, clean_rel

    def get_session_by_id(self, session_id: int) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            return dict(row) if row else None

    def list_vault_files(self, student_id: int) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, folder, rel_path, size_bytes, sha256, updated_at FROM student_vault_files WHERE student_id = ? ORDER BY folder, rel_path",
                (student_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if isinstance(d.get("updated_at"), datetime):
                    d["updated_at"] = d["updated_at"].isoformat(timespec="seconds")
                out.append(d)
            return out

    def get_vault_file_bytes(self, student_id: int, file_id: int) -> Optional[tuple[Dict[str, Any], bytes]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, folder, rel_path, size_bytes, sha256, content FROM student_vault_files WHERE student_id = ? AND id = ?",
                (student_id, file_id),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            raw = bytes(d.pop("content"))
            return d, raw

    def write_vault_file_chunk(
        self,
        student_id: int,
        folder: str,
        rel_path: str,
        chunk: bytes,
        sha256: str = "",
        append: bool = False,
        total_size: Optional[int] = None,
    ) -> Dict[str, Any]:
        fld, clean_rel = self._validate_vault_path(folder, rel_path)
        expected_size = total_size if total_size is not None else len(chunk)
        if expected_size > VAULT_MAX_FILE_BYTES or len(chunk) > VAULT_MAX_FILE_BYTES:
            raise ValueError("Tek dosya boyutu 15 MB sınırını aşıyor.")
        now = now_iso()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id, size_bytes FROM student_vault_files WHERE student_id = ? AND folder = ? AND rel_path = ?",
                (student_id, fld, clean_rel),
            ).fetchone()
            row_sum = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) AS used FROM student_vault_files WHERE student_id = ?",
                (student_id,),
            ).fetchone()
            used = int(row_sum["used"] if isinstance(row_sum, dict) else row_sum[0])
            old_size = int(existing["size_bytes"]) if existing else 0
            projected = (used + len(chunk)) if append else (used - old_size + expected_size)
            if projected > VAULT_MAX_TOTAL_BYTES:
                raise ValueError("Öğrenci profil kasası 50 MB kotasını aşıyor.")

            if append and existing:
                new_size = old_size + len(chunk)
                if new_size > VAULT_MAX_FILE_BYTES:
                    raise ValueError("Tek dosya boyutu 15 MB sınırını aşıyor.")
                if self.is_postgres:
                    conn.execute(
                        "UPDATE student_vault_files SET content = content || ?, size_bytes = ?, sha256 = ?, updated_at = ? WHERE id = ?",
                        (chunk, new_size, sha256, now, existing["id"]),
                    )
                else:
                    cur_raw = conn.execute("SELECT content FROM student_vault_files WHERE id = ?", (existing["id"],)).fetchone()["content"]
                    merged = bytes(cur_raw) + chunk
                    conn.execute(
                        "UPDATE student_vault_files SET content = ?, size_bytes = ?, sha256 = ?, updated_at = ? WHERE id = ?",
                        (merged, len(merged), sha256, now, existing["id"]),
                    )
            else:
                conn.execute(
                    """
                    INSERT INTO student_vault_files (student_id, folder, rel_path, size_bytes, sha256, content, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(student_id, folder, rel_path) DO UPDATE SET
                        size_bytes = excluded.size_bytes,
                        sha256 = excluded.sha256,
                        content = excluded.content,
                        updated_at = excluded.updated_at
                    """,
                    (student_id, fld, clean_rel, len(chunk), sha256, chunk, now),
                )
            new_sum_row = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) AS used FROM student_vault_files WHERE student_id = ?",
                (student_id,),
            ).fetchone()
            new_used = int(new_sum_row["used"] if isinstance(new_sum_row, dict) else new_sum_row[0])
            conn.execute("UPDATE students SET vault_used_bytes = ? WHERE id = ?", (new_used, student_id))
            return {"folder": fld, "rel_path": clean_rel, "vault_used_bytes": new_used}

    def prune_vault_files(self, student_id: int, keep_keys: List[tuple[str, str]]) -> int:
        keep_set = {(f, p.replace("\\", "/").strip("/")) for f, p in keep_keys}
        removed = 0
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, folder, rel_path FROM student_vault_files WHERE student_id = ?",
                (student_id,),
            ).fetchall()
            for r in rows:
                if (r["folder"], r["rel_path"]) not in keep_set:
                    conn.execute("DELETE FROM student_vault_files WHERE id = ?", (r["id"],))
                    removed += 1
            new_sum_row = conn.execute(
                "SELECT COALESCE(SUM(size_bytes), 0) AS used FROM student_vault_files WHERE student_id = ?",
                (student_id,),
            ).fetchone()
            new_used = int(new_sum_row["used"] if isinstance(new_sum_row, dict) else new_sum_row[0])
            conn.execute("UPDATE students SET vault_used_bytes = ? WHERE id = ?", (new_used, student_id))
        return removed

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
            pc_rows = conn.execute("SELECT * FROM pcs ORDER BY pc_id").fetchall()
            sess_rows = conn.execute(
                "SELECT * FROM sessions WHERE status IN ('active', 'paused', 'expired_locked') ORDER BY id DESC"
            ).fetchall()
        sess_by_pc: Dict[str, Dict[str, Any]] = {}
        for sr in sess_rows:
            d = dict(sr)
            if d["pc_id"] not in sess_by_pc:
                d["unlimited"] = bool(d["unlimited"])
                sess_by_pc[d["pc_id"]] = d
        result: List[Dict[str, Any]] = []
        for row in pc_rows:
            pc = dict(row)
            pc["processes"] = json.loads(pc.pop("processes_json", "[]") or "[]")
            pc["online"] = bool(pc["online"])
            pc["locked"] = bool(pc["locked"])
            pc["usb_write_enabled"] = bool(pc["usb_write_enabled"])
            pc["tamper_active"] = bool(pc["tamper_active"])
            pc["session"] = sess_by_pc.get(pc["pc_id"])
            result.append(pc)
        return result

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

    _ALLOWED_PC_FIELDS = frozenset({
        "locked", "online", "usb_write_enabled", "usb_write_until",
        "watching_by", "tamper_active", "active_window", "label",
    })

    def set_pc_field(self, pc_id: str, **fields: Any) -> None:
        if not fields:
            return
        for k in fields:
            if k not in self._ALLOWED_PC_FIELDS:
                raise ValueError(f"Geçersiz PC alanı: {k}")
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
        auth_method: str = "password",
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
                    operator_username, auth_method, status, unlimited, duration_seconds,
                    remaining_seconds, started_at, ends_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?)
                """,
                (
                    pc_id,
                    student_id,
                    student_no.strip(),
                    student_name.strip(),
                    class_name.strip().upper(),
                    operator_username,
                    auth_method,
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

    def tick_active_sessions(self, elapsed_seconds: int = 1) -> Dict[str, List[Dict[str, Any]]]:
        """Decrement active timed sessions by elapsed_seconds; return events to dispatch."""
        step = max(1, int(elapsed_seconds))
        events: Dict[str, List[Dict[str, Any]]] = {"warn_5m": [], "warn_1m": [], "expired": [], "usb_expired": []}
        now = now_iso()
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM sessions WHERE status = 'active' AND unlimited = 0").fetchall()
            for r in rows:
                rem = max(0, int(r["remaining_seconds"]) - step)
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
