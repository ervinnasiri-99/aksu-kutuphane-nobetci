"""Interactive configuration for the Windows launcher. Nothing is saved to disk."""

import queue
import threading
import tkinter as tk
from tkinter import ttk

from .kiosk_ui import button, entry, label
from .visuals import AMBER, BG, CARD, CYAN, FIELD, INK, LINE, MUTED, brand
from .ws_client import Client, discover, endpoint

COMPUTERS = tuple(f"PC-{n:02}" for n in range(1, 9))


class Setup(tk.Frame):
    def __init__(self, root, pc="PC-01", server=""):
        super().__init__(root, bg=BG, padx=28, pady=20)
        root.title("Aksu Kütüphane • Bağlantı")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.cancel)
        self.pack(fill="both", expand=True)
        self.result = None
        self.server = server
        self.client = None
        self.scans = queue.Queue()
        self.after_id = None
        self.feedback = tk.StringVar(root)
        self.allow = tk.BooleanVar(root, False)

        brand(self).pack(anchor="w", pady=(0, 10))
        label(self, "Sunucuya bağlan", 20, bold=True).pack(anchor="w", pady=(0, 12))

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(
            "Aksu.TCombobox",
            fieldbackground=FIELD,
            foreground=INK,
            background=FIELD,
            arrowcolor=CYAN,
            bordercolor=LINE,
            darkcolor=LINE,
            lightcolor=LINE,
            padding=5,
        )
        style.map(
            "Aksu.TCombobox",
            fieldbackground=[("readonly", FIELD)],
            foreground=[("readonly", INK)],
            bordercolor=[("focus", CYAN)],
        )
        panel = tk.Frame(
            self,
            bg=CARD,
            padx=20,
            pady=14,
            highlightthickness=1,
            highlightbackground=LINE,
        )
        panel.pack(fill="x")
        row = tk.Frame(panel, bg=CARD)
        row.pack(fill="x")
        label(row, "Bilgisayar", 10, MUTED).pack(side="left")
        self.pc = ttk.Combobox(
            row,
            values=COMPUTERS,
            state="readonly",
            width=9,
            font=("Segoe UI", 11),
            style="Aksu.TCombobox",
        )
        self.pc.set(pc)
        self.pc.pack(side="left", padx=12)
        self.scan_button = button(row, "Sunucu ara", self.scan)
        self.scan_button.pack(side="right")
        label(panel, "Sunucu adresi", 10, MUTED).pack(anchor="w", pady=(10, 4))
        self.address = ttk.Combobox(
            panel, width=36, font=("Segoe UI", 12), style="Aksu.TCombobox"
        )
        self.address.set(server)
        self.address.pack(fill="x", ipady=3)
        label(panel, "Örnek  wss://kutuphane.okul:8443", 9, MUTED).pack(anchor="w")
        self.secret = entry(panel, "Bağlantı anahtarı")
        self.secret.configure(show="•")
        self.secret.bind("<Return>", lambda _: self.connect())
        label(panel, "Anahtar bu bilgisayara kaydedilmez.", 9, MUTED).pack(anchor="w")
        self.check = tk.Checkbutton(
            panel,
            text="İzole test ağında şifresiz bağlantıya izin ver",
            variable=self.allow,
            bg=CARD,
            fg=INK,
            selectcolor=BG,
            activebackground=CARD,
            activeforeground=CYAN,
            font=("Segoe UI", 10),
        )
        self.check.pack(anchor="w", pady=(10, 0))

        label(
            self,
            "",
            10,
            AMBER,
            textvariable=self.feedback,
            wraplength=390,
            height=3,
            anchor="w",
        ).pack(fill="x")
        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x")
        self.demo_button = button(actions, "Demo aç", self.demo)
        self.demo_button.pack(side="left")
        self.abort = button(actions, "Vazgeç", self.abort_connection)
        self.go = button(actions, "Bağlan    →", self.connect, True)
        self.go.pack(side="right")
        self.address.focus_set()

    def scan(self):
        pc = self.pc.get()
        self.scan_button.configure(state="disabled")
        self.go.configure(state="disabled")
        self.feedback.set("Yerel ağda sunucu aranıyor…")
        scans = self.scans

        def worker():
            try:
                scans.put(discover(pc))
            except OSError:
                scans.put(None)

        threading.Thread(target=worker, daemon=True).start()
        self.after_id = self.after(100, self.scan_result)

    def scan_result(self):
        try:
            addresses = self.scans.get_nowait()
        except queue.Empty:
            self.after_id = self.after(100, self.scan_result)
            return
        self.after_id = None
        self.scan_button.configure(state="normal")
        self.go.configure(state="normal")
        self.address.configure(values=addresses or ())
        if addresses:
            self.feedback.set(
                "Adres listesinden seçim yapın. Anahtarı girmeden önce adresi nöbetçiyle doğrulayın."
            )
            self.address.focus_set()
        elif addresses is None:
            self.feedback.set("Ağ keşfi kullanılamıyor. Adresi elle girin.")
        else:
            self.feedback.set("Sunucu bulunamadı. Adresi elle girebilirsiniz.")

    def connect(self):
        if self.client or self.go["state"] == "disabled":
            return
        pc = self.pc.get()
        try:
            self.server = self.address.get().strip()
            url = endpoint(self.server, pc, self.allow.get())
            self.client = Client(pc, url, self.secret.get())
        except ValueError as exc:
            self.feedback.set(str(exc))
            return
        self.secret.delete(0, "end")
        self.feedback.set("Sunucudan oturum durumu bekleniyor…")
        self.controls(False)
        threading.Thread(target=self.client.run, daemon=True).start()
        self.after_id = self.after(100, self.check_connection)

    def abort_connection(self):
        if self.after_id:
            self.after_cancel(self.after_id)
            self.after_id = None
        self.client.stopped.set()
        self.client = None
        self.controls(True)
        self.feedback.set("Bağlantı denemesi iptal edildi.")
        self.secret.focus_set()

    def controls(self, enabled):
        state = "normal" if enabled else "disabled"
        for control in (
            self.address,
            self.secret,
            self.go,
            self.demo_button,
            self.scan_button,
            self.check,
        ):
            control.configure(state=state)
        self.pc.configure(state="readonly" if enabled else "disabled")
        if enabled:
            self.abort.pack_forget()
            self.go.pack(side="right")
        else:
            self.go.pack_forget()
            self.abort.pack(side="right")

    def check_connection(self):
        self.after_id = None
        try:
            event, value = self.client.events.get_nowait()
        except queue.Empty:
            event = None
        if event == "online":
            self.result = self.client.pc_id, self.client, value
            self.finish()
        elif event in ("offline", "denied"):
            self.client.stopped.set()
            self.client = None
            self.controls(True)
            self.feedback.set(
                value
                if event == "denied"
                else "Bağlantı kurulamadı. Adresi ve ağı kontrol edin."
            )
            self.secret.focus_set()
        else:
            self.after_id = self.after(100, self.check_connection)

    def demo(self):
        self.result = self.pc.get(), None, None
        self.finish()

    def cancel(self):
        if self.client:
            self.client.stopped.set()
        self.finish()

    def finish(self):
        if self.after_id:
            self.after_cancel(self.after_id)
        self.master.protocol("WM_DELETE_WINDOW", self.master.destroy)
        self.destroy()
