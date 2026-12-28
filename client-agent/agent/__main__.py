import argparse
import ctypes
import os
import sys
import threading
import tkinter as tk

if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

from .hardening import get_agent_secret
from .kiosk_ui import Window
from .setup_ui import COMPUTERS, Setup
from .ui_bridge import ElectronUIBridge, find_electron_launch_cmd
from .ws_client import Client, discover, endpoint


def main():
    parser = argparse.ArgumentParser(description="Aksu Kütüphane • Öğrenci")
    parser.add_argument("--pc", choices=COMPUTERS, default=os.getenv("AKSU_PC_ID"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--server", help="wss://sunucu:port")
    mode.add_argument(
        "--discover", action="store_true", help="Yerel sunucuları listele"
    )
    mode.add_argument("--demo", action="store_true", help="Ağsız önizleme")
    mode.add_argument("--setup", action="store_true", help="Bağlantı ekranını aç")
    mode.add_argument(
        "--check", action="store_true", help="Pencere bileşenlerini sınayıp çık"
    )
    parser.add_argument(
        "--allow-insecure", action="store_true", help="Şifresiz yerel ağda ws:// kullan"
    )
    parser.add_argument(
        "--tamper-event", default="", help="Watchdog yeniden başlatma müdahale olayı"
    )
    parser.add_argument(
        "--ui", choices=("auto", "electron", "tk"), default=os.getenv("AKSU_UI", "auto"),
        help="Arayüz motoru (auto: varsa Electron Liquid Glass, yoksa Tkinter)",
    )
    args = parser.parse_args()
    pc = args.pc or ("PC-01" if args.demo or args.check or args.setup else None)
    if pc not in COMPUTERS:
        parser.error("--pc PC-01 … PC-08 gerekli.")
    if args.discover:
        print("\n".join(discover(pc)) or "Sunucu bulunamadı.")
        return
    client = None
    outbox = None
    if not args.demo and not args.check and not args.setup:
        try:
            url = endpoint(
                args.server or os.getenv("AKSU_SERVER", ""),
                pc,
                args.allow_insecure,
            )
            client = Client(pc, url, get_agent_secret(), initial_tamper=args.tamper_event)
        except ValueError as exc:
            parser.error(str(exc))

    use_electron = (
        not args.check
        and (args.ui == "electron" or (args.ui == "auto" and find_electron_launch_cmd() is not None))
    )
    if use_electron:
        bridge = ElectronUIBridge(
            pc_id=pc,
            client=client,
            setup_mode=bool(args.setup),
            server_hint=os.getenv("AKSU_SERVER", ""),
        )
        bridge.run()
        return

    root = tk.Tk()
    if args.setup:
        setup = Setup(root, pc, os.getenv("AKSU_SERVER", ""))
        root.wait_window(setup)
        if setup.result is None:
            root.destroy()
            return
        pc, client, outbox = setup.result
    if args.check:
        root.withdraw()
        Setup(root, pc).demo()
        window = Window(root, pc, None)
        window.demo({"type": "session_request", "requested_minutes": 10})
        window.toggle()
        window.message({"type": "session_end"})
        root.destroy()
        return
    Window(root, pc, client, outbox)
    if client and outbox is None:
        threading.Thread(target=client.run, daemon=True).start()
    try:
        root.mainloop()
    finally:
        if client:
            client.stopped.set()


if __name__ == "__main__":
    main()
