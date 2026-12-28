"""Akıllı Tam Sert Anti-Tamper Motoru: sistem aracı, yasaklı oyun, saat hilesi, kayıt defteri ve odak çalma tespiti."""
from __future__ import annotations

import os
import sys
import time
from typing import Dict, Iterable, List, Optional, Tuple

import psutil

from .hardening import TASKMGR_REG_PATH, set_task_manager_disabled
from .screen_share import capture_jpeg_b64
from .usb_guard import REG_PATH as USB_REG_PATH, enforce_usb_no_exec, set_usb_write_protect

DEFAULT_TAMPER_TOOLS = frozenset({
    "taskmgr.exe",
    "regedit.exe",
    "mmc.exe",
    "procexp.exe",
    "procexp64.exe",
    "processhacker.exe",
    "systeminformer.exe",
    "taskkill.exe",
    "cmd.exe",
    "powershell.exe",
    "pwsh.exe",
    "msconfig.exe",
})

DEFAULT_VPN_TOOLS = frozenset({
    "openvpn.exe",
    "wireguard.exe",
    "protonvpn.exe",
    "psiphon3.exe",
    "tor.exe",
    "hotspotshield.exe",
    "warp-svc.exe",
    "cloudflare warp.exe",
    "ultrasurf.exe",
    "lantern.exe",
})

CLOCK_DRIFT_THRESHOLD_SECONDS = 60.0
COOLDOWN_SECONDS = 15.0
HARDWARE_UNPLUG_GRACE_SECONDS = 5.0


def _count_win32_hid_devices() -> Optional[int]:
    """Count attached keyboards/mice/HID peripherals on Windows via GetRawInputDeviceList (<1ms)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        count = ctypes.c_uint(0)
        cb_size = 16 if ctypes.sizeof(ctypes.c_void_p) == 8 else 8
        ctypes.windll.user32.GetRawInputDeviceList(None, ctypes.byref(count), cb_size)
        return int(count.value)
    except Exception:
        return None


class TamperDetector:
    def __init__(self, cooldown_seconds: float = COOLDOWN_SECONDS) -> None:
        self._cooldown = float(cooldown_seconds)
        self._last_fired: Dict[str, float] = {}
        self._clock_baseline: float = time.time() - time.monotonic()
        self._focus_steals: List[float] = []
        self._my_pid = os.getpid()
        self._hid_baseline: Optional[int] = _count_win32_hid_devices()
        self._hid_drop_since: Optional[float] = None

    def _allow_fire(self, event_key: str, now_m: Optional[float] = None) -> bool:
        now = time.monotonic() if now_m is None else now_m
        prev = self._last_fired.get(event_key, -1e9)
        if now - prev < self._cooldown:
            return False
        self._last_fired[event_key] = now
        return True

    def check_processes(
        self,
        banned_apps: Iterable[str] = (),
        exempt_tools: Iterable[str] = (),
        proc_iter=None,
    ) -> Optional[Tuple[str, str]]:
        """Detect & terminate bypass system tools or banned games/apps."""
        exempt = {str(x).strip().lower() for x in (exempt_tools or ()) if str(x).strip()}
        banned = {str(x).strip().lower() for x in (banned_apps or ()) if str(x).strip()}
        tamper_tools = DEFAULT_TAMPER_TOOLS - exempt

        iterator = proc_iter if proc_iter is not None else psutil.process_iter(["pid", "name"])
        for proc in iterator:
            try:
                info = proc.info if hasattr(proc, "info") else proc
                pid = info.get("pid")
                if pid == self._my_pid:
                    continue
                raw_name = str(info.get("name") or "").strip()
                low = raw_name.lower()
                if not low:
                    continue
                if low in tamper_tools:
                    try:
                        if hasattr(proc, "terminate"):
                            proc.terminate()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                    if self._allow_fire(f"tool:{low}"):
                        return "tamper_tool", f"Yetkisiz sistem aracı tespit edildi ve kapatıldı: {raw_name}"
                elif low in DEFAULT_VPN_TOOLS and low not in exempt:
                    try:
                        if hasattr(proc, "terminate"):
                            proc.terminate()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                    if self._allow_fire(f"vpn:{low}"):
                        return "vpn_proxy", f"VPN / Proxy aracı tespit edildi ve kapatıldı: {raw_name}"
                elif low in banned:
                    try:
                        if hasattr(proc, "terminate"):
                            proc.terminate()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                    if self._allow_fire(f"banned:{low}"):
                        return "banned_app", f"Yasaklı uygulama tespit edildi ve kapatıldı: {raw_name}"
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return None

    def check_usb_exec(self) -> Optional[Tuple[str, str]]:
        killed = enforce_usb_no_exec()
        if killed and self._allow_fire("usb_exec"):
            return "usb_exec", f"USB bellekten çalıştırılabilir dosya engellendi: {', '.join(killed)}"
        return None

    def check_clock_tamper(
        self,
        wall_now: Optional[float] = None,
        mono_now: Optional[float] = None,
    ) -> Optional[Tuple[str, str]]:
        """Detect manual Windows system clock changes (>60s jump vs monotonic clock)."""
        w = time.time() if wall_now is None else wall_now
        m = time.monotonic() if mono_now is None else mono_now
        current_offset = w - m
        drift = current_offset - self._clock_baseline
        if abs(drift) > CLOCK_DRIFT_THRESHOLD_SECONDS:
            self._clock_baseline = current_offset
            if self._allow_fire("clock_tamper", now_m=m):
                direction = "ileri" if drift > 0 else "geri"
                mins = max(1, int(round(abs(drift) / 60.0)))
                return "clock_tamper", f"Sistem saati müdahalesi tespit edildi ({mins} dk {direction} alındı)."
        return None

    def check_registry_integrity(self, locked: bool, usb_write_enabled: bool) -> Optional[Tuple[str, str]]:
        """Verify Windows kiosk/USB registry guards haven't been altered externally."""
        if sys.platform != "win32":
            return None
        try:
            import winreg

            if not usb_write_enabled:
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, USB_REG_PATH) as k:
                        val, _ = winreg.QueryValueEx(k, "WriteProtect")
                        if int(val) != 1:
                            set_usb_write_protect(True)
                            if self._allow_fire("reg_usb"):
                                return "registry_tamper", "USB WriteProtect kayıt defteri değeri değiştirildi; geri yüklendi."
                except OSError:
                    pass

            if locked:
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TASKMGR_REG_PATH) as k:
                        val, _ = winreg.QueryValueEx(k, "DisableTaskMgr")
                        if int(val) != 1:
                            set_task_manager_disabled(True)
                            if self._allow_fire("reg_taskmgr"):
                                return "registry_tamper", "Görev Yöneticisi kilidi (DisableTaskMgr) değiştirildi; geri yüklendi."
                except OSError:
                    pass
        except Exception:
            pass
        return None

    def record_focus_steal(self, now_m: Optional[float] = None) -> Optional[Tuple[str, str]]:
        """Trigger tamper if foreign windows repeatedly try to steal focus over the lock screen."""
        now = time.monotonic() if now_m is None else now_m
        self._focus_steals = [t for t in self._focus_steals if now - t <= 5.0]
        self._focus_steals.append(now)
        if len(self._focus_steals) >= 4:
            self._focus_steals.clear()
            if self._allow_fire("focus_tamper", now_m=now):
                return "focus_tamper", "Kilit ekranı üzerine tekrarlı pencere açma girişimi tespit edildi."
        return None

    def check_hardware_unplug(
        self,
        device_count: Optional[int] = None,
        now_m: Optional[float] = None,
    ) -> Optional[Dict[str, str]]:
        """Non-locking alert if USB keyboard/mouse/HID peripheral count stays dropped for >= 5s."""
        cur = _count_win32_hid_devices() if device_count is None else device_count
        if cur is None:
            return None
        now = time.monotonic() if now_m is None else now_m
        if self._hid_baseline is None:
            self._hid_baseline = cur
            return None
        if cur >= self._hid_baseline:
            self._hid_baseline = cur
            self._hid_drop_since = None
            return None
        if self._hid_drop_since is None:
            self._hid_drop_since = now
            return None
        if now - self._hid_drop_since >= HARDWARE_UNPLUG_GRACE_SECONDS:
            missing = self._hid_baseline - cur
            self._hid_baseline = cur
            self._hid_drop_since = None
            if self._allow_fire("hardware_unplug", now_m=now):
                return {
                    "type": "hardware_unplug",
                    "severity": "warning",
                    "missing_count": str(missing),
                    "detail": f"USB çevre birimi (klavye/fare/kulaklık) söküldü ve 5 sn boyunca geri takılmadı (-{missing} cihaz).",
                }
        return None

    def run_all(
        self,
        *,
        locked: bool,
        usb_write_enabled: bool,
        banned_apps: Iterable[str] = (),
        exempt_tools: Iterable[str] = (),
    ) -> Optional[Dict[str, str]]:
        hit = (
            self.check_processes(banned_apps=banned_apps, exempt_tools=exempt_tools)
            or self.check_usb_exec()
            or self.check_clock_tamper()
            or self.check_registry_integrity(locked=locked, usb_write_enabled=usb_write_enabled)
        )
        if not hit:
            return None
        event, detail = hit
        payload: Dict[str, str] = {
            "type": "tamper_alert",
            "severity": "critical",
            "event": event,
            "detail": detail,
        }
        snap = capture_jpeg_b64(max_width=960, quality=50)
        if snap:
            b64, _, _ = snap
            if len(b64) <= 220_000:
                payload["evidence_b64"] = b64
        return payload
