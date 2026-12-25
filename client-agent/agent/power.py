"""Uzaktan güç yönetimi (shutdown/restart), uygulama sonlandırma ve yasaklı uygulama engeli."""
from __future__ import annotations

import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

import psutil

SYSTEM_IGNORE = {
    "system", "system idle process", "registry", "smss.exe", "csrss.exe",
    "wininit.exe", "services.exe", "lsass.exe", "svchost.exe", "explorer.exe",
    "dwm.exe", "taskhostw.exe", "sihost.exe", "ctfmon.exe", "python.exe",
    "pythonw.exe", "aksuogrenci.exe",
}


def execute_power(action: str, dry_run: bool = False) -> Tuple[bool, str]:
    action = (action or "").lower().strip()
    if action not in ("shutdown", "restart"):
        return False, f"Desteklenmeyen güç komutu: {action}"
    if dry_run or sys.platform != "win32":
        return True, f"Güç komutu ({action}) simüle edildi."
    flag = "/s" if action == "shutdown" else "/r"
    try:
        subprocess.Popen(["shutdown", flag, "/t", "5", "/f"], creationflags=0x08000000)
        return True, f"Bilgisayar 5 saniye içinde {'kapatılıyor' if action == 'shutdown' else 'yeniden başlatılıyor'}."
    except OSError as exc:
        return False, f"Güç komutu başarısız: {exc}"


def kill_process(pid: Optional[int] = None, name: str = "") -> Tuple[bool, str]:
    killed = 0
    target_name = (name or "").strip().lower()
    if pid is not None:
        try:
            p = psutil.Process(int(pid))
            p.terminate()
            killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
            pass
    if killed == 0 and target_name:
        for p in psutil.process_iter(["pid", "name"]):
            try:
                if (p.info.get("name") or "").lower() == target_name:
                    p.terminate()
                    killed += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    if killed > 0:
        return True, f"{killed} süreç sonlandırıldı ({name or pid})."
    return False, f"Süreç bulunamadı veya kapatılamadı ({name or pid})."


def enforce_banned_apps(banned_apps: List[str]) -> List[str]:
    banned = {b.strip().lower() for b in (banned_apps or []) if b and b.strip()}
    if not banned:
        return []
    killed: List[str] = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            pname = (p.info.get("name") or "").lower()
            if pname in banned:
                p.terminate()
                killed.append(p.info.get("name") or pname)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return killed


def list_user_processes(limit: int = 25) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen = set()
    for p in psutil.process_iter(["pid", "name"]):
        try:
            name = p.info.get("name") or ""
            low = name.lower()
            if not name or low in SYSTEM_IGNORE or low in seen:
                continue
            seen.add(low)
            items.append({"pid": p.info["pid"], "name": name, "title": ""})
            if len(items) >= limit:
                break
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return items
