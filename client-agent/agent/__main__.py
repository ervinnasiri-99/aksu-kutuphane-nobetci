import argparse
import os
import threading
import tkinter as tk

from .kiosk_ui import Window
from .setup_ui import COMPUTERS, Setup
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
    args = parser.parse_args()
    pc = args.pc or ("PC-01" if args.demo or args.check or args.setup else None)
    if pc not in COMPUTERS:
        parser.error("--pc PC-01 … PC-08 gerekli.")
    if args.discover:
        print("\n".join(discover(pc)) or "Sunucu bulunamadı.")
        return
    client = None
    if not args.demo and not args.check and not args.setup:
        try:
            url = endpoint(
                args.server or os.getenv("AKSU_SERVER", ""),
                pc,
                args.allow_insecure,
            )
            client = Client(pc, url, os.getenv("AKSU_AGENT_SECRET"))
        except ValueError as exc:
            parser.error(str(exc))
    root = tk.Tk()
    if args.check:
        root.withdraw()
        Setup(root, pc).demo()
        window = Window(root, pc, None)
        window.demo({"type": "session_request", "requested_minutes": 10})
        window.toggle()
        window.message({"type": "session_end"})
        root.destroy()
        return
    server = args.server or os.getenv("AKSU_SERVER", "")
    show_setup = args.setup
    while True:
        outbox = None
        if show_setup:
            setup = Setup(root, pc, server)
            root.wait_window(setup)
            if setup.result is None:
                root.destroy()
                return
            pc, client, outbox = setup.result
            server = setup.server
        window = Window(root, pc, client, outbox)
        if client and outbox is None:
            threading.Thread(target=client.run, daemon=True).start()
        try:
            root.mainloop()
        finally:
            if client:
                client.stopped.set()
        if not window.retry_setup:
            break
        window.leave()
        show_setup = True


if __name__ == "__main__":
    main()
