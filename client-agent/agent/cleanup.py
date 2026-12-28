"""Gün sonu öğrenci ortamı temizliği (güvenlik kilitli: yalnızca Windows öğrenci profili veya açık target_home)."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import psutil

STUDENT_APPS = {
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
    "winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe",
    "code.exe", "vlc.exe", "sumatrapdf.exe", "notepad.exe",
    "mspaint.exe", "acrord32.exe", "acrobat.exe",
}


def _close_student_apps() -> int:
    if sys.platform != "win32":
        return 0
    closed = 0
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if (p.info.get("name") or "").lower() in STUDENT_APPS:
                p.terminate()
                closed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return closed


def _clear_directory_contents(directory: Path) -> int:
    if not directory.exists() or not directory.is_dir():
        return 0
    removed = 0
    for entry in list(directory.iterdir()):
        if entry.name.lower() in ("desktop.ini", "thumbs.db"):
            continue
        # Safety: never delete any git repository directory
        if entry.is_dir() and (entry / ".git").exists():
            continue
        try:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
            removed += 1
        except OSError:
            continue
    return removed


def _clear_browser_profiles(home: Path) -> int:
    targets = [
        home / "AppData" / "Local" / "Google" / "Chrome" / "User Data" / "Default",
        home / "AppData" / "Local" / "Microsoft" / "Edge" / "User Data" / "Default",
    ]
    files_to_remove = ["History", "History-journal", "Cookies", "Login Data", "Web Data", "Current Session", "Current Tabs"]
    cleared = 0
    for profile in targets:
        if not profile.exists():
            continue
        for fname in files_to_remove:
            fp = profile / fname
            if fp.exists():
                try:
                    fp.unlink()
                    cleared += 1
                except OSError:
                    pass
        cache = profile / "Cache"
        if cache.exists():
            shutil.rmtree(cache, ignore_errors=True)
            cleared += 1
    return cleared


def run_cleanup(
    close_apps: bool = True,
    clear_folders: Optional[Iterable[str]] = None,
    clear_browsers: bool = True,
    target_home: Optional[Path] = None,
) -> Tuple[bool, str]:
    # HARD SAFETY GUARD:
    # 1. Never touch real Path.home() on non-Windows unless target_home is explicitly passed.
    # 2. On Windows, NEVER touch real Path.home() unless running as the dedicated 'Ogrenci'
    #    kiosk account AND AKSU_ALLOW_CLEANUP=1 is explicitly set (protects dev/admin PCs!).
    if target_home is None:
        if sys.platform != "win32":
            return True, "Temizlik simüle edildi (Windows dışı ortamda gerçek kullanıcı dizinine dokunulmadı)."
        win_user = (os.environ.get("USERNAME") or Path.home().name or "").strip().lower()
        allow_env = os.environ.get("AKSU_ALLOW_CLEANUP", "").strip().lower() in ("1", "true", "yes")
        if win_user != "ogrenci" or not allow_env:
            return True, f"Güvenlik kilidi: '{win_user}' kullanıcısında gerçek klasör temizliği engellendi."

    home = Path(target_home) if target_home else Path.home()
    folders: List[str] = list(clear_folders) if clear_folders is not None else ["Desktop", "Downloads", "Documents"]

    closed = _close_student_apps() if close_apps else 0
    removed = 0
    for folder in folders:
        safe_name = Path(folder).name
        if safe_name in ("Desktop", "Downloads", "Documents", "Pictures", "Videos"):
            removed += _clear_directory_contents(home / safe_name)

    browser_items = _clear_browser_profiles(home) if clear_browsers else 0
    return True, f"Temizlik tamamlandı: {closed} uygulama kapatıldı, {removed} dosya/klasör ve {browser_items} tarayıcı verisi silindi."
