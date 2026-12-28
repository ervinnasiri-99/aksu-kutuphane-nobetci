"""Wi-Fi & Hotspot Koruması: MEB/FATİH dışı kablosuz ağları tespit eder, keser ve nöbetçiden izin ister."""
from __future__ import annotations

import re
import subprocess
import sys
from typing import Any, Dict, List, Optional

DEFAULT_ALLOWED_WIFIS = ("fatih", "f@tih", "meb")


def _run_netsh(args: List[str], timeout: int = 5) -> str:
    if sys.platform != "win32":
        return ""
    try:
        out = subprocess.check_output(
            ["netsh", *args],
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=0x08000000,
        )
        for enc in ("utf-8", "cp857", "cp1254", "latin-1"):
            try:
                return out.decode(enc)
            except UnicodeDecodeError:
                continue
        return out.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def get_connected_wifi() -> Optional[Dict[str, str]]:
    """Return {'ssid': ..., 'bssid': ..., 'signal': ...} if Wi-Fi is currently connected, else None."""
    txt = _run_netsh(["wlan", "show", "interfaces"])
    if not txt:
        return None
    ssid = ""
    bssid = ""
    signal = ""
    connected = False
    for raw_line in txt.splitlines():
        line = raw_line.strip()
        if ":" not in line:
            continue
        key, val = [x.strip() for x in line.split(":", 1)]
        low_k = key.lower()
        if low_k in ("state", "durum") and any(w in val.lower() for w in ("connected", "bağlı", "bagli")):
            connected = True
        elif low_k == "ssid" and val:
            ssid = val
        elif low_k == "bssid" and val:
            bssid = val
        elif low_k in ("signal", "sinyal") and val:
            signal = val
    if connected and ssid:
        return {"ssid": ssid, "bssid": bssid, "signal": signal}
    return None


def list_visible_wifis(limit: int = 20) -> List[Dict[str, Any]]:
    """List nearby visible Wi-Fi SSIDs and signal strengths."""
    txt = _run_netsh(["wlan", "show", "networks", "mode=bssid"])
    if not txt:
        return []
    networks: List[Dict[str, Any]] = []
    seen = set()
    cur_ssid = ""
    cur_auth = ""
    cur_sig = ""

    def _flush() -> None:
        if cur_ssid and cur_ssid.lower() not in seen:
            seen.add(cur_ssid.lower())
            networks.append({"ssid": cur_ssid, "auth": cur_auth, "signal": cur_sig})

    for raw_line in txt.splitlines():
        line = raw_line.strip()
        if re.match(r"^SSID\s+\d+\s*:", line, re.IGNORECASE):
            _flush()
            cur_ssid = line.split(":", 1)[1].strip()
            cur_auth = ""
            cur_sig = ""
        elif ":" in line and cur_ssid:
            k, v = [x.strip() for x in line.split(":", 1)]
            lk = k.lower()
            if lk in ("authentication", "kimlik doğrulama", "kimlik dogrulama") and not cur_auth:
                cur_auth = v
            elif lk in ("signal", "sinyal") and not cur_sig:
                cur_sig = v
    _flush()
    return networks[:limit]


def disconnect_wifi() -> bool:
    if sys.platform != "win32":
        return True
    try:
        subprocess.run(
            ["netsh", "wlan", "disconnect"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=0x08000000,
        )
        return True
    except Exception:
        return False


def is_ssid_allowed(ssid: str, allowed_patterns: List[str], session_approved: set[str]) -> bool:
    clean = (ssid or "").strip().lower()
    if not clean:
        return True
    if clean in {s.strip().lower() for s in session_approved}:
        return True
    patterns = [p.strip().lower() for p in (allowed_patterns or list(DEFAULT_ALLOWED_WIFIS)) if p and p.strip()]
    if not patterns:
        patterns = list(DEFAULT_ALLOWED_WIFIS)
    return any(pat in clean for pat in patterns)
