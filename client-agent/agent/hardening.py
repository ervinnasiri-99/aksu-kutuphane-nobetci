"""Windows 11 Kiosk Hardening (64-bit safe): WH_KEYBOARD_LL, taskbar hide, topmost guard & Admin PIN."""
from __future__ import annotations

import ctypes
import hashlib
import hmac
import json
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Optional

TASKMGR_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Policies\System"
DATA_DIR = Path(os.environ.get("AKSU_DATA_DIR", r"C:\ProgramData\AksuKutuphane"))
CLEAN_EXIT_SENTINEL = Path(os.environ.get("AKSU_CLEAN_EXIT_FILE", str(DATA_DIR / "clean_exit.flag")))
SECRET_CONFIG_PATH = Path(os.environ.get("AKSU_SECRET_FILE", str(DATA_DIR / "secret.json")))
LOG_PATH = DATA_DIR / "agent.log"

_log = logging.getLogger("aksu.hardening")
_synced_pin_hash: str = ""


def _setup_log() -> None:
    if _log.handlers:
        return
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        _log.addHandler(fh)
        _log.setLevel(logging.INFO)
    except OSError:
        pass


def load_agent_secret_config(path: Optional[Path] = None) -> Dict[str, Any]:
    target = Path(path) if path is not None else SECRET_CONFIG_PATH
    try:
        if target.exists():
            data = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, ValueError):
        pass
    return {}


def get_agent_secret(path: Optional[Path] = None) -> str:
    env_val = os.environ.get("AKSU_AGENT_SECRET", "").strip()
    if env_val:
        return env_val
    return str(load_agent_secret_config(path).get("agent_secret") or "").strip()


def set_synced_pin_hash(pin_hash: str, path: Optional[Path] = None) -> None:
    global _synced_pin_hash
    cleaned = (pin_hash or "").strip()
    if not cleaned.startswith("pbkdf2_sha256$"):
        return
    _synced_pin_hash = cleaned
    target = Path(path) if path is not None else SECRET_CONFIG_PATH
    try:
        cfg = load_agent_secret_config(target)
        if cfg.get("emergency_pin_hash") != cleaned:
            cfg["emergency_pin_hash"] = cleaned
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except OSError:
        pass


def _verify_pbkdf2_hash(candidate: str, stored: str) -> bool:
    try:
        algo, salt_hex, expected_hex = stored.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", candidate.encode("utf-8"), bytes.fromhex(salt_hex), 120_000).hex()
        return hmac.compare_digest(dk, expected_hex)
    except Exception:
        return False


def verify_emergency_pin(candidate: str, secret_path: Optional[Path] = None) -> bool:
    cand = (candidate or "").strip()
    if not cand:
        return False
    # 1. Prefer server-synced PBKDF2 hash (in-memory or persisted in ACL-protected secret.json)
    pin_hash = _synced_pin_hash or str(load_agent_secret_config(secret_path).get("emergency_pin_hash") or "").strip()
    if pin_hash:
        return _verify_pbkdf2_hash(cand, pin_hash)
    # 2. Fallback for local dev/offline mode before first sync
    expected = os.environ.get("AKSU_EMERGENCY_PIN", "2026").strip()
    return bool(expected) and hmac.compare_digest(cand, expected)


def write_clean_exit_flag() -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CLEAN_EXIT_SENTINEL.write_text("admin_exit", encoding="utf-8")
    except OSError:
        pass


def set_task_manager_disabled(disabled: bool) -> bool:
    if sys.platform != "win32":
        return True
    try:
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, TASKMGR_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "DisableTaskMgr", 0, winreg.REG_DWORD, 1 if disabled else 0)
        return True
    except OSError:
        return False


def set_taskbar_visible(visible: bool) -> None:
    if sys.platform != "win32":
        return
    try:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL

        cmd = 5 if visible else 0  # SW_SHOW / SW_HIDE
        for cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            hwnd = user32.FindWindowW(cls, None)
            if hwnd:
                user32.ShowWindow(hwnd, cmd)
        # Never hide Progman (hiding Progman causes a black screen with white cursor)
        progman = user32.FindWindowW("Progman", None)
        if progman:
            user32.ShowWindow(progman, 5)
    except Exception:
        pass


def enforce_kiosk_topmost(tk_hwnd: int) -> None:
    """Keep lock screen topmost across entire virtual screen & minimize foreign foreground windows."""
    if sys.platform != "win32":
        return
    try:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        user32.GetSystemMetrics.restype = ctypes.c_int
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.UINT,
        ]
        user32.SetWindowPos.restype = wintypes.BOOL
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindowAsync.restype = wintypes.BOOL
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.AttachThreadInput.restype = wintypes.BOOL
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD

        set_taskbar_visible(False)

        # Cover full physical virtual screen (multi-monitor + DPI aware)
        vx = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
        vy = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
        vw = user32.GetSystemMetrics(78) or user32.GetSystemMetrics(0)  # SM_CXVIRTUALSCREEN
        vh = user32.GetSystemMetrics(79) or user32.GetSystemMetrics(1)  # SM_CYVIRTUALSCREEN

        HWND_TOPMOST = wintypes.HWND(-1)
        SWP_SHOWWINDOW = 0x0040

        top_hwnd = None
        if tk_hwnd:
            top_hwnd = user32.GetAncestor(wintypes.HWND(tk_hwnd), 2) or wintypes.HWND(tk_hwnd)  # GA_ROOT = 2
            user32.SetWindowPos(top_hwnd, HWND_TOPMOST, vx, vy, vw, vh, SWP_SHOWWINDOW)

        fg = user32.GetForegroundWindow()
        if fg:
            pid = wintypes.DWORD(0)
            fg_tid = user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
            if pid.value and pid.value != os.getpid():
                # Minimize any foreign window trying to steal focus while locked, then force focus to lock screen
                user32.ShowWindowAsync(fg, 6)  # SW_MINIMIZE
                if top_hwnd:
                    cur_tid = kernel32.GetCurrentThreadId()
                    attached = False
                    if fg_tid and fg_tid != cur_tid:
                        attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
                    try:
                        user32.BringWindowToTop(top_hwnd)
                        user32.SetForegroundWindow(top_hwnd)
                    finally:
                        if attached:
                            user32.AttachThreadInput(fg_tid, cur_tid, False)
    except Exception as exc:
        _setup_log()
        _log.warning("enforce_kiosk_topmost error: %s", exc)


class KeyboardLocker:
    def __init__(self, on_emergency_shortcut: Optional[Callable[[], None]] = None) -> None:
        self._on_emergency = on_emergency_shortcut
        self._locked = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._proc_ref = None  # keep GC-safe reference to ctypes callback
        self.hook_active = False

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        set_task_manager_disabled(self._locked)
        set_taskbar_visible(not self._locked)
        if sys.platform == "win32" and (self._thread is None or not self._thread.is_alive()):
            self._stop.clear()
            self._thread = threading.Thread(target=self._run_hook, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._locked = False
        self._stop.set()
        set_taskbar_visible(True)
        set_task_manager_disabled(False)

    def _run_hook(self) -> None:
        if sys.platform != "win32":
            return
        _setup_log()
        try:
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)

            LRESULT = ctypes.c_ssize_t
            WH_KEYBOARD_LL = 13
            WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
            WM_KEYUP, WM_SYSKEYUP = 0x0101, 0x0105

            VK_TAB = 0x09
            VK_RETURN = 0x0D
            VK_ESCAPE = 0x1B
            VK_SPACE = 0x20
            VK_LWIN = 0x5B
            VK_RWIN = 0x5C
            VK_APPS = 0x5D
            VK_SLEEP = 0x5F
            VK_F4 = 0x73
            VK_F11 = 0x7A
            VK_F12 = 0x7B
            VK_CONTROL = 0x11
            VK_SHIFT = 0x10
            VK_MENU = 0x12

            class KBDLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [
                    ("vkCode", wintypes.DWORD),
                    ("scanCode", wintypes.DWORD),
                    ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t),
                ]

            HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

            user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
            user32.SetWindowsHookExW.restype = wintypes.HHOOK
            user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
            user32.CallNextHookEx.restype = LRESULT
            user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
            user32.UnhookWindowsHookEx.restype = wintypes.BOOL
            user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
            user32.GetAsyncKeyState.restype = ctypes.c_short
            user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
            user32.PeekMessageW.restype = wintypes.BOOL
            user32.GetForegroundWindow.restype = wintypes.HWND
            user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            user32.GetWindowThreadProcessId.restype = wintypes.DWORD
            my_pid = os.getpid()

            def _is_down(vk: int) -> bool:
                return bool(user32.GetAsyncKeyState(vk) & 0x8000)

            def _fg_is_ours() -> bool:
                fg = user32.GetForegroundWindow()
                if not fg:
                    return False
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
                return pid.value == my_pid

            def _callback(nCode: int, wParam: int, lParam: int) -> int:
                if nCode >= 0:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    vk = int(kb.vkCode)
                    is_down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                    is_up = wParam in (WM_KEYUP, WM_SYSKEYUP)
                    ctrl = _is_down(VK_CONTROL)
                    shift = _is_down(VK_SHIFT)
                    alt = _is_down(VK_MENU) or bool(kb.flags & 0x20)

                    # Emergency Admin Shortcut: Ctrl + Shift + Alt + F12
                    if is_down and vk == VK_F12 and ctrl and shift and alt:
                        if self._on_emergency:
                            self._on_emergency()
                        return 1

                    if self._locked and (is_down or is_up):
                        # Always block Win / Apps / Sleep keys (down AND up!)
                        if vk in (VK_LWIN, VK_RWIN, VK_APPS, VK_SLEEP):
                            return 1
                        # Block ALL keys if foreground window is NOT our lock screen (stops F5/typing reaching Chrome!)
                        if not _fg_is_ours():
                            return 1
                        if is_down:
                            # Alt+Tab, Alt+Esc, Alt+F4, Alt+Space, Alt+Enter
                            if alt and vk in (VK_TAB, VK_ESCAPE, VK_F4, VK_SPACE, VK_RETURN):
                                return 1
                            # Ctrl+Esc, Ctrl+Shift+Esc (Task Manager), Ctrl+Alt+Tab
                            if ctrl and vk == VK_ESCAPE:
                                return 1
                            # F5 / F11 while locked
                            if vk in (0x74, VK_F11):
                                return 1
                return user32.CallNextHookEx(None, nCode, wParam, lParam)

            proc = HOOKPROC(_callback)
            self._proc_ref = proc
            hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, proc, None, 0)
            if not hook:
                err = ctypes.get_last_error()
                _log.error("SetWindowsHookExW FAILED winerr=%s", err)
                self.hook_active = False
                return

            self.hook_active = True
            _log.info("KEYBOARD_HOOK_OK hook=%s pid=%s", hook, os.getpid())

            msg = wintypes.MSG()
            while not self._stop.is_set():
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
                self._stop.wait(0.01)

            user32.UnhookWindowsHookEx(hook)
            self.hook_active = False
            _log.info("KEYBOARD_HOOK_STOPPED")
        except Exception as exc:
            self.hook_active = False
            _log.exception("KeyboardLocker exception: %s", exc)
