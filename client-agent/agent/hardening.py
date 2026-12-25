"""Windows 11 Kiosk Hardening: Alt+Tab, Alt+F4, Win tuşu, Görev Yöneticisi engeli ve Acil Yönetici PIN'i."""
from __future__ import annotations

import hmac
import os
import sys
import threading
from typing import Callable, Optional

TASKMGR_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Policies\System"


def verify_emergency_pin(candidate: str) -> bool:
    expected = os.environ.get("AKSU_EMERGENCY_PIN", "2026").strip()
    return bool(expected) and hmac.compare_digest((candidate or "").strip(), expected)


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


class KeyboardLocker:
    def __init__(self, on_emergency_shortcut: Optional[Callable[[], None]] = None) -> None:
        self._on_emergency = on_emergency_shortcut
        self._locked = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        set_task_manager_disabled(self._locked)
        if sys.platform == "win32" and self._locked and (self._thread is None or not self._thread.is_alive()):
            self._stop.clear()
            self._thread = threading.Thread(target=self._run_hook, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._locked = False
        self._stop.set()
        set_task_manager_disabled(False)

    def _run_hook(self) -> None:
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            WH_KEYBOARD_LL = 13
            WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
            VK_TAB, VK_ESCAPE, VK_LWIN, VK_RWIN, VK_F4, VK_F12 = 0x09, 0x1B, 0x5B, 0x5C, 0x73, 0x7B
            VK_CONTROL, VK_SHIFT, VK_MENU = 0x11, 0x10, 0x12

            class KBDLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [
                    ("vkCode", wintypes.DWORD),
                    ("scanCode", wintypes.DWORD),
                    ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
                ]

            HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

            def _is_down(vk: int) -> bool:
                return bool(user32.GetAsyncKeyState(vk) & 0x8000)

            def _callback(nCode: int, wParam: int, lParam: int) -> int:
                if nCode >= 0 and wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    vk = kb.vkCode
                    ctrl, shift = _is_down(VK_CONTROL), _is_down(VK_SHIFT)
                    alt = _is_down(VK_MENU) or bool(kb.flags & 0x20)
                    if vk == VK_F12 and ctrl and shift and alt:
                        if self._on_emergency:
                            self._on_emergency()
                        return 1
                    if self._locked:
                        if vk in (VK_LWIN, VK_RWIN) or (alt and vk in (VK_TAB, VK_F4, VK_ESCAPE)) or (ctrl and vk == VK_ESCAPE):
                            return 1
                return user32.CallNextHookEx(None, nCode, wParam, lParam)

            proc = HOOKPROC(_callback)
            hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, proc, kernel32.GetModuleHandleW(None), 0)
            if not hook:
                return
            msg = wintypes.MSG()
            while not self._stop.is_set():
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
                else:
                    self._stop.wait(0.02)
            user32.UnhookWindowsHookEx(hook)
        except Exception:
            return
