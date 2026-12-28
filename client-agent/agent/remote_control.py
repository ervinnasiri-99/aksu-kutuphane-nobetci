"""Uzaktan ekran kontrolü (fare/klavye SendInput) ve nöbetçi sesli yayın oynatıcı (winsound)."""
from __future__ import annotations

import base64
import ctypes
import queue
import sys
import threading
from typing import Any, Dict

# ---------- Voice Audio Playback Queue ----------
_audio_q: "queue.Queue[bytes]" = queue.Queue(maxsize=24)
_audio_started = False
_audio_lock = threading.Lock()


def _audio_worker() -> None:
    while True:
        wav_bytes = _audio_q.get()
        try:
            if sys.platform == "win32" and wav_bytes:
                import winsound
                winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)
        except Exception:
            pass


def play_voice_chunk(wav_b64: str) -> bool:
    global _audio_started
    if not wav_b64:
        return False
    try:
        raw = base64.b64decode(wav_b64)
        if len(raw) < 44 or len(raw) > 512_000:
            return False
    except Exception:
        return False
    with _audio_lock:
        if not _audio_started:
            _audio_started = True
            threading.Thread(target=_audio_worker, daemon=True).start()
    try:
        _audio_q.put_nowait(raw)
    except queue.Full:
        try:
            _audio_q.get_nowait()
        except queue.Empty:
            pass
        try:
            _audio_q.put_nowait(raw)
        except queue.Full:
            pass
    return True


# ---------- Remote Mouse & Keyboard Control (Win32 SendInput) ----------
if sys.platform == "win32":
    from ctypes import wintypes

    INPUT_MOUSE = 0
    INPUT_KEYBOARD = 1

    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_RIGHTDOWN = 0x0008
    MOUSEEVENTF_RIGHTUP = 0x0010
    MOUSEEVENTF_MIDDLEDOWN = 0x0020
    MOUSEEVENTF_MIDDLEUP = 0x0040
    MOUSEEVENTF_WHEEL = 0x0800
    MOUSEEVENTF_VIRTUALDESK = 0x4000
    MOUSEEVENTF_ABSOLUTE = 0x8000

    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004

    ULONG_PTR = ctypes.c_size_t

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _user32.SendInput.restype = wintypes.UINT

    _SPECIAL_VK = {
        "Enter": 0x0D,
        "Backspace": 0x08,
        "Tab": 0x09,
        "Escape": 0x1B,
        "Delete": 0x2E,
        "ArrowLeft": 0x25,
        "ArrowUp": 0x26,
        "ArrowRight": 0x27,
        "ArrowDown": 0x28,
        "Home": 0x24,
        "End": 0x23,
        "PageUp": 0x21,
        "PageDown": 0x22,
        " ": 0x20,
        "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74, "F6": 0x75,
        "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
    }

    def _send_inputs(*items: _INPUT) -> None:
        arr = (_INPUT * len(items))(*items)
        _user32.SendInput(len(items), arr, ctypes.sizeof(_INPUT))

    def _mouse_input(flags: int, nx: float = 0.0, ny: float = 0.0, data: int = 0) -> _INPUT:
        dx = max(0, min(65535, int(round(nx * 65535))))
        dy = max(0, min(65535, int(round(ny * 65535))))
        inp = _INPUT()
        inp.type = INPUT_MOUSE
        inp.union.mi = _MOUSEINPUT(dx=dx, dy=dy, mouseData=data & 0xFFFFFFFF, dwFlags=flags, time=0, dwExtraInfo=0)
        return inp

    def _vk_input(vk: int, keyup: bool = False) -> _INPUT:
        inp = _INPUT()
        inp.type = INPUT_KEYBOARD
        inp.union.ki = _KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if keyup else 0, time=0, dwExtraInfo=0)
        return inp

    def _unicode_input(ch: str, keyup: bool = False) -> _INPUT:
        inp = _INPUT()
        inp.type = INPUT_KEYBOARD
        flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if keyup else 0)
        inp.union.ki = _KEYBDINPUT(wVk=0, wScan=ord(ch), dwFlags=flags, time=0, dwExtraInfo=0)
        return inp


def handle_remote_input(msg: Dict[str, Any]) -> None:
    if sys.platform != "win32":
        return
    try:
        kind = str(msg.get("kind") or "")
        nx = float(msg.get("x", 0.0))
        ny = float(msg.get("y", 0.0))
        abs_flags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK

        if kind == "move":
            _send_inputs(_mouse_input(abs_flags, nx, ny))
        elif kind == "click":
            btn = str(msg.get("button") or "left")
            if btn == "right":
                _send_inputs(
                    _mouse_input(abs_flags | MOUSEEVENTF_RIGHTDOWN, nx, ny),
                    _mouse_input(abs_flags | MOUSEEVENTF_RIGHTUP, nx, ny),
                )
            elif btn == "middle":
                _send_inputs(
                    _mouse_input(abs_flags | MOUSEEVENTF_MIDDLEDOWN, nx, ny),
                    _mouse_input(abs_flags | MOUSEEVENTF_MIDDLEUP, nx, ny),
                )
            else:
                _send_inputs(
                    _mouse_input(abs_flags | MOUSEEVENTF_LEFTDOWN, nx, ny),
                    _mouse_input(abs_flags | MOUSEEVENTF_LEFTUP, nx, ny),
                )
        elif kind == "dblclick":
            _send_inputs(
                _mouse_input(abs_flags | MOUSEEVENTF_LEFTDOWN, nx, ny),
                _mouse_input(abs_flags | MOUSEEVENTF_LEFTUP, nx, ny),
                _mouse_input(abs_flags | MOUSEEVENTF_LEFTDOWN, nx, ny),
                _mouse_input(abs_flags | MOUSEEVENTF_LEFTUP, nx, ny),
            )
        elif kind == "wheel":
            delta = int(msg.get("delta", 0))
            _send_inputs(_mouse_input(MOUSEEVENTF_WHEEL, 0, 0, data=delta))
        elif kind == "key":
            key = str(msg.get("key") or "")
            ctrl = bool(msg.get("ctrl"))
            alt = bool(msg.get("alt"))
            if ctrl and len(key) == 1 and key.isascii():
                vk = ord(key.upper())
                _send_inputs(_vk_input(0x11), _vk_input(vk), _vk_input(vk, True), _vk_input(0x11, True))
            elif key in _SPECIAL_VK:
                vk = _SPECIAL_VK[key]
                seq = []
                if ctrl: seq.append(_vk_input(0x11))
                if alt: seq.append(_vk_input(0x12))
                seq.extend([_vk_input(vk), _vk_input(vk, True)])
                if alt: seq.append(_vk_input(0x12, True))
                if ctrl: seq.append(_vk_input(0x11, True))
                _send_inputs(*seq)
            elif len(key) == 1:
                _send_inputs(_unicode_input(key), _unicode_input(key, True))
    except Exception:
        pass
