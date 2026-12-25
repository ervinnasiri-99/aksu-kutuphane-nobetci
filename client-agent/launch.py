"""Entry point for the Windows executable. Double-click starts a local demo."""

import os
import sys
from tkinter import messagebox

from agent.__main__ import main

if __name__ == "__main__":
    if len(sys.argv) == 1 and not os.getenv("AKSU_SERVER"):
        sys.argv.append("--demo")
    try:
        main()
    except SystemExit as exc:
        if exc.code and not sys.stderr:
            messagebox.showerror(
                "Aksu Kütüphane",
                "Sunucu adresini, PC kimliğini ve bağlantı anahtarını kontrol edin.",
            )
        raise
