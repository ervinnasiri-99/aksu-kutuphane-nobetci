"""Aksu Uçak Bakım Teknolojisi MTAL (aksuucakbakim.meb.k12.tr) otomatik duyuru & haber çekici."""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request
from typing import Dict, List

MEB_BASE = "https://aksuucakbakim.meb.k12.tr"
MEB_AJAX_URL = f"{MEB_BASE}/tema/icerik_listele_ajax.php"
CAT_DUYURULAR = "1546112"
CAT_HABERLER = "1546111"

CACHE_TTL_SECONDS = 900.0  # 15 minutes
_lock = threading.Lock()
_cached_at: float = 0.0
_cached_items: List[Dict[str, str]] = []


def _fetch_meb_category(kategori: str, kind: str, length: int = 4) -> List[Dict[str, str]]:
    payload = urllib.parse.urlencode({
        "draw": "1",
        "start": "0",
        "length": str(length),
        "kategori": kategori,
    }).encode("utf-8")
    req = urllib.request.Request(
        MEB_AJAX_URL,
        data=payload,
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "User-Agent": "AksuKutuphane/1.0",
            "Referer": f"{MEB_BASE}/",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    out: List[Dict[str, str]] = []
    for row in (data.get("data") or [])[:length]:
        title = str(row.get("BASLIK") or "").strip()
        if not title:
            continue
        raw_date = str(row.get("BASLANGICTARIHI") or "").strip()
        # Format YYYY-MM-DD -> DD.MM.YYYY if applicable
        if len(raw_date) >= 10 and raw_date[4] == "-" and raw_date[7] == "-":
            raw_date = f"{raw_date[8:10]}.{raw_date[5:7]}.{raw_date[0:4]}"
        link = str(row.get("LINK") or "").strip()
        if link and not link.startswith("http"):
            link = f"{MEB_BASE}/{link.lstrip('/')}"
        out.append({"title": title, "date": raw_date, "url": link, "kind": kind})
    return out


def get_school_news(limit: int = 6, force_refresh: bool = False) -> List[Dict[str, str]]:
    """Return cached latest announcements & news from aksuucakbakim.meb.k12.tr (never blocks long)."""
    global _cached_at, _cached_items
    now = time.monotonic()
    with _lock:
        if not force_refresh and _cached_items and (now - _cached_at) < CACHE_TTL_SECONDS:
            return list(_cached_items[:limit])

    items: List[Dict[str, str]] = []
    try:
        items.extend(_fetch_meb_category(CAT_DUYURULAR, "duyuru", length=3))
    except Exception:
        pass
    try:
        items.extend(_fetch_meb_category(CAT_HABERLER, "haber", length=3))
    except Exception:
        pass

    with _lock:
        if items:
            _cached_items = items
            _cached_at = now
        elif not _cached_items:
            _cached_at = now - (CACHE_TTL_SECONDS - 120.0)  # retry in 2 min if offline
        return list(_cached_items[:limit])
