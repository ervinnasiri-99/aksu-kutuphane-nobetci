"""UI-independent session clock and protocol validation."""

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

DURATIONS = (10, 40, 80)
REQUEST_NAMES = {
    "session_request": "Oturum",
    "extend_request": "Süre uzatma",
    "usb_write_request": "USB yazma izni",
}


def clean(value, limit=120):
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def duration(value):
    return value if type(value) is int and 0 <= value <= 31_536_000 else 0


@dataclass
class Session:
    status: str = "locked"
    session_id: int | None = None
    student: str = ""
    seconds: int = 0
    budget: int = 0
    since: float = 0
    unlimited: bool = False
    usb_approved: bool = False
    usb_until: float | None = None
    rules: tuple[str, ...] = ()
    pending: dict[str, tuple[str, float]] = field(default_factory=dict)

    def retry_in(self, kind, now):
        previous = self.pending.get(kind)
        return max(0, math.ceil(30 - (now - previous[1]))) if previous else 0

    def track(self, request, now):
        kind = request["type"]
        if self.retry_in(kind, now):
            raise ValueError(f"{REQUEST_NAMES[kind]} talebiniz zaten iletildi.")
        request["request_id"] = uuid4().hex
        if kind in ("extend_request", "usb_write_request"):
            request["session_id"] = self.session_id
        self.pending[kind] = (request["request_id"], now)

    def result(self, msg):
        kind = msg.get("request_type")
        if not isinstance(kind, str) or kind not in self.pending:
            return ""
        if self.pending[kind][0] != msg.get("request_id"):
            return ""
        decision = msg.get("decision")
        if decision not in ("approved", "rejected", "dismissed"):
            return ""
        del self.pending[kind]
        default = "Onaylandı." if decision == "approved" else "Onaylanmadı."
        return f"{REQUEST_NAMES[kind]} • {clean(msg.get('reason'), 64) or default}"

    def usb_clock(self, now):
        if not self.usb_approved:
            return ""
        if self.usb_until is None:
            return "USB onaylandı"
        minutes, seconds = divmod(max(0, math.ceil(self.usb_until - now)), 60)
        return f"USB  {minutes:02}:{seconds:02}"

    def remaining(self, now):
        elapsed = max(0, now - self.since) if self.status == "active" else 0
        return max(0, math.ceil(self.seconds - elapsed))

    def clock(self, now):
        if self.unlimited:
            return "Sınırsız"
        minutes, seconds = divmod(self.remaining(now), 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02}"

    def reset(self):
        self.pending.clear()
        self.status = "locked"
        self.session_id = None
        self.student = ""
        self.seconds = 0
        self.budget = 0
        self.since = 0
        self.unlimited = False
        self.usb_approved = False
        self.usb_until = None

    def tick(self, now):
        if self.usb_until is not None and now >= self.usb_until:
            self.usb_approved = False
            self.usb_until = None
        if self.status == "active" and not self.unlimited and not self.remaining(now):
            self.reset()
            return "Süreniz doldu. Uzatma için nöbetçiye başvurun."
        return ""

    def apply(self, msg, now):
        kind = msg.get("type")
        if kind == "request_result":
            return self.result(msg)
        if kind == "session_end":
            self.reset()
            return clean(msg.get("reason")) or "Oturum sonlandırıldı."
        if kind == "session_state":
            rules = msg.get("library_rules")
            if isinstance(rules, list):
                self.rules = tuple(clean(r, 250) for r in rules[:20] if clean(r))
            status = msg.get("status")
            sid = msg.get("session_id")
            if status == "locked" and self.status == "locked":
                return ""
            if status not in ("active", "paused") or type(sid) is not int or sid <= 0:
                self.reset()
                return ""
            feedback = ""
            if sid != self.session_id:
                if "session_request" in self.pending:
                    feedback = "Oturumunuz başladı."
                self.reset()
            elif "extend_request" in self.pending and (
                msg.get("unlimited") is True
                or duration(msg.get("remaining_seconds")) > self.remaining(now) + 5
            ):
                del self.pending["extend_request"]
                feedback = "Oturum süreniz uzatıldı."
            seconds = duration(msg.get("remaining_seconds"))
            added = seconds - self.remaining(now)
            if not self.budget or self.unlimited:
                self.budget = seconds
            elif added > 5:
                self.budget += added
            self.session_id = sid
            self.status = status
            self.student = clean(msg.get("student_name"), 48)
            self.seconds = seconds
            self.since = now
            self.unlimited = msg.get("unlimited") is True
            self.usb_approved = msg.get("usb_write_enabled") is True
            if not self.usb_approved:
                self.usb_until = None
            elif "usb_write_until" in msg:
                until = msg["usb_write_until"]
                self.usb_until = None
                if until is not None:
                    try:
                        end = datetime.fromisoformat(until)
                        # Server timestamps without an offset use the school's local time.
                        self.usb_until = (
                            now + (end - datetime.now(end.tzinfo)).total_seconds()
                        )
                    except (TypeError, ValueError, OverflowError):
                        self.usb_approved = False
            if self.usb_approved:
                self.pending.pop("usb_write_request", None)
            return self.tick(now) or feedback
        if kind == "usb_write_grant" and self.session_id is not None:
            self.pending.pop("usb_write_request", None)
            minutes = duration(msg.get("duration_minutes"))
            self.usb_approved = msg.get("enabled") is True
            self.usb_until = (
                now + minutes * 60 if self.usb_approved and minutes else None
            )
            return (
                "USB talebi onaylandı." if self.usb_approved else "USB izni sona erdi."
            )
        return ""

    def request(self, kind, *, student_no="", minutes=40, reason="", drive=""):
        if minutes not in DURATIONS:
            raise ValueError("Geçerli bir süre seçin.")
        if kind == "session_request" and self.status == "locked":
            number = student_no.strip()
            if not re.fullmatch(r"[0-9]{1,12}", number):
                raise ValueError("Okul numaranızı yalnızca rakamla girin.")
            return {"type": kind, "student_no": number, "requested_minutes": minutes}
        if self.status != "active":
            raise ValueError("Aktif oturum bulunamadı.")
        why = clean(reason, 160)
        if not why:
            raise ValueError("Lütfen kısa bir gerekçe girin.")
        if kind == "extend_request" and not self.unlimited:
            return {"type": kind, "reason": why, "requested_minutes": minutes}
        if kind == "usb_write_request" and not self.usb_approved:
            drive = drive.strip().upper()
            if not re.fullmatch("[A-Z]:", drive):
                raise ValueError("Sürücü harfini E: biçiminde girin.")
            return {"type": kind, "drive": drive, "reason": why}
        raise ValueError("Bu talep şu an kullanılamıyor.")
