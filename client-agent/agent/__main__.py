import argparse
import os
import threading
import tkinter as tk

from .kiosk_ui import Window
from .ws_client import Client, discover, endpoint


def main():
    parser = argparse.ArgumentParser(description="Aksu Kütüphane • Öğrenci")
    computers = [f"PC-{n:02}" for n in range(1, 9)]
    parser.add_argument("--pc", choices=computers, default=os.getenv("AKSU_PC_ID"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--server", help="wss://sunucu:port")
    mode.add_argument(
        "--discover", action="store_true", help="Yerel sunucuları listele"
    )
    mode.add_argument("--demo", action="store_true", help="Ağsız önizleme")
    mode.add_argument(
        "--check", action="store_true", help="Pencere bileşenlerini sınayıp çık"
    )
    parser.add_argument(
        "--allow-insecure", action="store_true", help="Şifresiz yerel ağda ws:// kullan"
    )
    args = parser.parse_args()
    pc = args.pc or ("PC-01" if args.demo or args.check else None)
    if pc not in computers:
        parser.error("--pc PC-01 … PC-08 gerekli.")
    if args.discover:
        print("\n".join(discover(pc)) or "Sunucu bulunamadı.")
        return
    client = None
    if not args.demo and not args.check:
        try:
            url = endpoint(
                args.server or os.getenv("AKSU_SERVER", ""),
                pc,
                os.getenv("AKSU_AGENT_SECRET"),
                args.allow_insecure,
            )
        except ValueError as exc:
            parser.error(str(exc))
        client = Client(pc, url)
    root = tk.Tk()
    if args.check:
        root.withdraw()
        window = Window(root, pc, None)
        window.demo({"type": "session_request", "requested_minutes": 10})
        window.toggle()
        window.message({"type": "session_end"})
        root.destroy()
        return
    Window(root, pc, client)
    if client:
        threading.Thread(target=client.run, daemon=True).start()
    try:
        root.mainloop()
    finally:
        if client:
            client.stopped.set()


if __name__ == "__main__":
    main()
