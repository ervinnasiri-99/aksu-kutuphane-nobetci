#!/usr/bin/env python3
"""
Aksu Uçak Bakım Teknolojileri MTAL — Masaüstü Nöbetçi Uygulaması
Arka planda FastAPI sunucusunu başlatır ve tarayıcı sekmesi yerine
doğrudan bağımsız masaüstü uygulama penceresi açar (Windows 11 WebView2 / Linux GTK veya --app modu).
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SERVER_DIR = ROOT_DIR / "server"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

HOST = os.environ.get("AKSU_HOST", "0.0.0.0")
PORT = int(os.environ.get("AKSU_PORT", "8080"))
APP_URL = f"http://127.0.0.1:{PORT}"
APP_TITLE = "Aksu Uçak Bakım Teknolojileri MTAL — Kütüphane Nöbetçi"


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _start_embedded_server() -> None:
    if _port_open(PORT):
        return
    import uvicorn
    from app.main import app

    config = uvicorn.Config(app, host=HOST, port=PORT, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(50):
        if _port_open(PORT):
            return
        time.sleep(0.1)


def _open_linux_gtk_window() -> bool:
    if sys.platform != "linux":
        return False
    gtk_script = Path(__file__).resolve().parent / "gtk_window.py"
    sys_py = "/usr/bin/python3"
    if Path(sys_py).exists() and gtk_script.exists():
        res = subprocess.run([sys_py, str(gtk_script), APP_URL, APP_TITLE])
        return res.returncode == 0
    return False


def _open_app_mode_fallback() -> bool:
    candidates = [
        "msedge",
        "chrome",
        "google-chrome",
        "chromium",
        "chromium-browser",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for bin_name in candidates:
        path = shutil.which(bin_name) or (bin_name if Path(bin_name).exists() else None)
        if path:
            proc = subprocess.Popen([
                path,
                f"--app={APP_URL}",
                "--window-size=1380,860",
                "--class=AksuKutuphaneNobetci",
            ])
            proc.wait()
            return True
    if _open_linux_gtk_window():
        return True
    ff = shutil.which("firefox")
    if ff:
        subprocess.Popen([ff, "--new-window", APP_URL])
        return True
    return False


def main() -> None:
    _start_embedded_server()
    try:
        import webview  # type: ignore

        webview.create_window(
            APP_TITLE,
            APP_URL,
            width=1380,
            height=860,
            min_size=(1024, 680),
            background_color="#0a0b0d",
        )
        webview.start(debug=False)
    except Exception:
        if not _open_app_mode_fallback():
            print(f"Masaüstü pencere motoru bulunamadı. Uygulama şu adreste açık: {APP_URL}")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
