"""Open setup on double-click unless deployment variables are configured."""

import os
import sys
from tkinter import messagebox

from student.__main__ import main

if __name__ == "__main__":
    if len(sys.argv) == 1 and not all(
        os.getenv(k) for k in ("AKSU_SERVER", "AKSU_PC_ID", "AKSU_AGENT_SECRET")
    ):
        sys.argv.append("--setup")
    try:
        main()
    except SystemExit as exc:
        if exc.code and not sys.stderr:
            messagebox.showerror(
                "Aksu Kütüphane",
                "Sunucu adresini, PC kimliğini ve bağlantı anahtarını kontrol edin.",
            )
        raise
