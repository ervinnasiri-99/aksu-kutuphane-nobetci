"""Büyük öğrenci uyarı popup'lı canlı ekran akışı (screen_watch_start / screen_watch_stop)."""
from __future__ import annotations

import base64
import io
import logging
import threading
from typing import Callable, Optional, Tuple

log = logging.getLogger("aksu.agent")


def capture_jpeg_b64(max_width: int = 1280, quality: int = 58) -> Optional[Tuple[str, int, int]]:
    try:
        from PIL import ImageGrab

        try:
            img = ImageGrab.grab(all_screens=False)
        except Exception:
            img = ImageGrab.grab()
        if img.mode != "RGB":
            img = img.convert("RGB")
        w, h = img.size
        if w > max_width:
            ratio = max_width / float(w)
            img = img.resize((max_width, max(1, int(h * ratio))))
            w, h = img.size
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii"), w, h
    except Exception as exc:
        log.warning("SCREEN_CAPTURE_ERR: %s", exc)
        return None


class ScreenStreamer:
    def __init__(self, send_fn: Callable[[dict], None], interval: float = 0.8) -> None:
        self._send = send_fn
        self._interval = interval
        self._stop_ev = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, notice_seconds: int = 3) -> None:
        self.stop()
        self._stop_ev.clear()
        delay = max(0, min(15, int(notice_seconds)))
        log.info("SCREEN_WATCH_START delay=%s", delay)
        self._thread = threading.Thread(target=self._loop, args=(delay,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_ev.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _loop(self, notice_seconds: int) -> None:
        if notice_seconds > 0 and self._stop_ev.wait(notice_seconds):
            return
        sent_first = False
        while not self._stop_ev.is_set():
            frame = capture_jpeg_b64()
            if frame:
                b64, w, h = frame
                try:
                    self._send({"type": "screen_frame", "mime": "image/jpeg", "data_b64": b64, "width": w, "height": h})
                    if not sent_first:
                        log.info("SCREEN_FRAME_SENT %sx%s bytes=%s", w, h, len(b64))
                        sent_first = True
                except Exception as exc:
                    log.warning("SCREEN_SEND_ERR: %s", exc)
                    break
            if self._stop_ev.wait(self._interval):
                break
