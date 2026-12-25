"""Zararsız eğlenceli Anti-Tamper uyarı ekranı ve sunucu alarm paketi."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, Dict, Optional

from .hardening import verify_emergency_pin


def build_tamper_payload(event: str, detail: str, student_name: str = "") -> Dict[str, str]:
    return {
        "type": "tamper_alert",
        "severity": "critical",
        "event": event,
        "detail": detail,
        "student_name": student_name.strip(),
    }


def format_tamper_headline(student_name: str = "") -> str:
    who = student_name.strip()
    return f"{who} — YAKALANDIN!" if who else "YAKALANDIN!"


class TamperOverlay:
    def __init__(self, root: tk.Misc, student_name: str = "", detail: str = "", on_dismiss: Optional[Callable[[], None]] = None) -> None:
        self.root = root
        self.on_dismiss = on_dismiss
        self._phase = 0
        self._closed = False

        self.win = tk.Toplevel(root)
        self.win.title("Aksu Kütüphane — Güvenlik Uyarısı")
        self.win.attributes("-topmost", True)
        try:
            self.win.attributes("-fullscreen", True)
        except tk.TclError:
            self.win.geometry("900x560")
        self.win.protocol("WM_DELETE_WINDOW", lambda: None)
        self.win.configure(bg="#18080c")

        self.card = tk.Frame(self.win, bg="#18080c", padx=40, pady=36)
        self.card.place(relx=0.5, rely=0.5, anchor="center")

        self.lbl_head = tk.Label(self.card, text=format_tamper_headline(student_name), font=("Segoe UI", 34, "bold"), fg="#ff4d6d", bg="#18080c")
        self.lbl_head.pack(pady=(0, 12))
        self.lbl_fun = tk.Label(
            self.card,
            text="Sen naneyi yedin, işin yaş! Nöbetçiye anlık bildirim gitti.",
            font=("Segoe UI", 20, "bold"),
            fg="#ffffff",
            bg="#18080c",
            wraplength=760,
            justify="center",
        )
        self.lbl_fun.pack(pady=(0, 14))
        self.lbl_detail = tk.Label(
            self.card,
            text=detail or "Kütüphane istemcisine yetkisiz müdahale tespit edildi ve kayıt altına alındı.",
            font=("Segoe UI", 12),
            fg="#fca5a5",
            bg="#18080c",
        )
        self.lbl_detail.pack(pady=(0, 24))

        pin_row = tk.Frame(self.card, bg="#18080c")
        pin_row.pack()
        tk.Label(pin_row, text="Yönetici PIN:", fg="#cbd5e1", bg="#18080c", font=("Segoe UI", 11)).pack(side="left", padx=(0, 8))
        self.pin_var = tk.StringVar()
        entry = tk.Entry(pin_row, textvariable=self.pin_var, show="*", width=12, font=("Segoe UI", 12), bg="#261017", fg="#fff", insertbackground="#fff")
        entry.pack(side="left", padx=(0, 8))
        entry.bind("<Return>", lambda _e: self._try_pin())
        tk.Button(pin_row, text="Kilidi Kapat", command=self._try_pin, bg="#08b6d4", fg="#fff", relief="flat", padx=12, pady=4).pack(side="left")

        self.lbl_err = tk.Label(self.card, text="", fg="#fbbf24", bg="#18080c", font=("Segoe UI", 10))
        self.lbl_err.pack(pady=(8, 0))
        self._animate()

    def _try_pin(self) -> None:
        if verify_emergency_pin(self.pin_var.get()):
            self.close()
        else:
            self.lbl_err.config(text="Hatalı yönetici PIN kodu.")

    def _animate(self) -> None:
        if self._closed:
            return
        self._phase = (self._phase + 1) % 2
        bg = "#18080c" if self._phase == 0 else "#2a0a12"
        fg = "#ff4d6d" if self._phase == 0 else "#ffd166"
        try:
            for w in (self.win, self.card, self.lbl_fun, self.lbl_detail, self.lbl_err):
                w.configure(bg=bg)
            self.lbl_head.configure(bg=bg, fg=fg)
            self.win.after(650, self._animate)
        except tk.TclError:
            self._closed = True

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_dismiss:
            self.on_dismiss()
