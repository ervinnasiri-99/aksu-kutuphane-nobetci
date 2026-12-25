"""UI-independent session clock and protocol validation."""

import math
import re
from dataclasses import dataclass

DURATIONS = (10, 40, 80)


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
    since: float = 0
    unlimited: bool = False
    usb_approved: bool = False
    usb_until: float | None = None
    rules: tuple[str, ...] = ()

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
        self.status = "locked"
        self.session_id = None
        self.student = ""
        self.seconds = 0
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
        if kind == "session_end":
            self.reset()
            return clean(msg.get("reason")) or "Oturum sonlandırıldı."
        if kind == "session_state":
            rules = msg.get("library_rules")
            if isinstance(rules, list):
                self.rules = tuple(clean(r, 250) for r in rules[:20] if clean(r))
            status = msg.get("status")
            sid = msg.get("session_id")
            if status not in ("active", "paused") or type(sid) is not int or sid <= 0:
                self.reset()
                return ""
            if sid != self.session_id:
                self.reset()
            self.session_id = sid
            self.status = status
            self.student = clean(msg.get("student_name"), 48)
            self.seconds = duration(msg.get("remaining_seconds"))
            self.since = now
            self.unlimited = msg.get("unlimited") is True
            self.usb_approved = msg.get("usb_write_enabled") is True
            if not self.usb_approved:
                self.usb_until = None
            return self.tick(now)
        if kind == "usb_write_grant" and self.session_id is not None:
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
