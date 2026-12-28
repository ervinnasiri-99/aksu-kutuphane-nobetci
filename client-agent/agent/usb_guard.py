"""Windows USB Salt-Okunur (WriteProtect) + USB'den .exe çalıştırma engeli."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List, Tuple

import psutil

REG_PATH = r"SYSTEM\CurrentControlSet\Control\StorageDevicePolicies"
POLICY_REM_DISK = r"SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices\{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}"
BLOCKED_USB_EXTS = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".scr", ".com"}


def set_usb_write_protect(readonly: bool) -> Tuple[bool, str]:
    if sys.platform != "win32":
        return True, f"USB WriteProtect={'1' if readonly else '0'} (simülasyon - Linux)"
    try:
        import winreg

        val = 1 if readonly else 0
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "WriteProtect", 0, winreg.REG_DWORD, val)
        try:
            with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, POLICY_REM_DISK, 0, winreg.KEY_SET_VALUE) as pkey:
                winreg.SetValueEx(pkey, "Deny_Write", 0, winreg.REG_DWORD, val)
        except OSError:
            pass
        mode = "Tüm USB Sürücüleri Salt Okunur (WriteProtect=1)" if readonly else "Tüm USB Sürücüleri Yazma İzni Açık (WriteProtect=0)"
        return True, f"USB politikası güncellendi: {mode}"
    except PermissionError:
        return False, "USB WriteProtect ayarı için Yönetici/SYSTEM yetkisi gerekiyor."
    except OSError as exc:
        return False, f"USB kayıt defteri hatası: {exc}"


def list_removable_drives() -> List[str]:
    if sys.platform != "win32":
        return []
    try:
        import ctypes

        DRIVE_REMOVABLE = 2
        drives: List[str] = []
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for idx in range(26):
            if bitmask & (1 << idx):
                root = f"{chr(65 + idx)}:\\"
                if ctypes.windll.kernel32.GetDriveTypeW(root) == DRIVE_REMOVABLE:
                    drives.append(root.upper())
        return drives
    except Exception:
        return []


def enforce_usb_no_exec(removable_roots: List[str] | None = None) -> List[str]:
    roots = [r.upper() for r in (removable_roots if removable_roots is not None else list_removable_drives())]
    if not roots:
        return []
    killed: List[str] = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            exe = (proc.info.get("exe") or "").upper()
            if not exe:
                continue
            if any(exe.startswith(r) for r in roots) and Path(exe).suffix.lower() in BLOCKED_USB_EXTS:
                proc.terminate()
                killed.append(proc.info.get("name") or os.path.basename(exe))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return killed
