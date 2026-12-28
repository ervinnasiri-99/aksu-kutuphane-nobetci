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
    "pythonw.exe", "aksuogrenci.exe", "textinputhost.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "lockapp.exe",
    "runtimebroker.exe", "applicationframehost.exe", "systemsettings.exe",
    "widgets.exe", "widgetservice.exe", "msedgewebview2.exe", "conhost.exe",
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
    """Return ONLY real visible user-space desktop applications with their window titles."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080

            user32.IsWindowVisible.argtypes = [wintypes.HWND]
            user32.IsWindowVisible.restype = wintypes.BOOL
            user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
            user32.GetWindowTextLengthW.restype = ctypes.c_int
            user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            user32.GetWindowTextW.restype = ctypes.c_int
            user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            user32.GetWindowThreadProcessId.restype = wintypes.DWORD
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long

            found: List[Tuple[int, str]] = []
            WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

            @WNDENUMPROC
            def _enum_cb(hwnd, _lparam):
                if not user32.IsWindowVisible(hwnd):
                    return True
                ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                if ex & WS_EX_TOOLWINDOW:
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = (buf.value or "").strip()
                if not title or title in ("Program Manager", "Windows Input Experience"):
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value:
                    found.append((int(pid.value), title))
                return True

            user32.EnumWindows(_enum_cb, 0)

            items: List[Dict[str, Any]] = []
            seen_pids = set()
            for pid, title in found:
                if pid in seen_pids:
                    continue
                try:
                    p = psutil.Process(pid)
                    name = p.name() or ""
                    low = name.lower()
                    if not name or low in SYSTEM_IGNORE:
                        continue
                    seen_pids.add(pid)
                    items.append({"pid": pid, "name": name, "title": title[:120]})
                    if len(items) >= limit:
                        break
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            return items
        except Exception:
            pass

    items = []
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
