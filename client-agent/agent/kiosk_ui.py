"""Student window. All Tk operations stay on the main thread."""

import datetime
import os
import queue
import time
import tkinter as tk
from pathlib import Path
from tkinter import font

from .anti_tamper import TamperOverlay
from .hardening import (
    KeyboardLocker,
    enforce_kiosk_topmost,
    set_taskbar_visible,
    verify_emergency_pin,
    write_clean_exit_flag,
)
from .session import DURATIONS, REQUEST_NAMES, Session, clean

_TR_DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
_TR_MONTHS = (
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)
_LOGO_PATH = Path(__file__).resolve().parent / "aksu-logo.png"

BG, CARD, FIELD = "#0b0e11", "#151c23", "#212d37"
INK, MUTED, CYAN, AMBER = "#f1f7fa", "#a6b9c7", "#27cee7", "#ffcb79"


def label(parent, text, size=11, color=INK, bold=False, **options):
    return tk.Label(
        parent,
        text=text,
        bg=parent["bg"],
        fg=color,
        justify="left",
        font=("Segoe UI", size, "bold" if bold else "normal"),
        **options,
    )


def button(parent, text, command, primary=False):
    return tk.Button(
        parent,
        text=text,
        command=command,
        cursor="hand2",
        bd=0,
        padx=12,
        pady=8,
        font=("Segoe UI", 10, "bold"),
        bg=CYAN if primary else FIELD,
        fg=BG if primary else INK,
        activebackground=INK,
        activeforeground=BG,
        disabledforeground="#748896",
        relief="flat",
    )


def entry(parent, caption, value="", show=""):
    label(parent, caption, 10, MUTED).pack(anchor="w", pady=(10, 4))
    field = tk.Entry(
        parent,
        bg=FIELD,
        fg=INK,
        insertbackground=CYAN,
        relief="flat",
        font=("Segoe UI", 13),
        width=16,
        show=show,
        highlightthickness=1,
        highlightbackground=FIELD,
        highlightcolor=CYAN,
    )
    field.pack(fill="x", ipady=6)
    field.insert(0, value)
    return field


class Window:
    def __init__(self, root, pc, client, outbox=None):
        self.root, self.pc, self.client = root, pc, client
        self.display = "Tektur" if "Tektur" in font.families(root) else "Segoe UI"
        self.session = Session()
        self.outbox = outbox
        self.mini = False
        self.form = None
        self.denied = False
        self.feedback = tk.StringVar(root)
        self.timer = tk.StringVar(root)
        self.usb_timer = tk.StringVar(root)
        self.wall_clock = tk.StringVar(root)
        self.wall_date = tk.StringVar(root)
        self.countdown = None
        self.notice = None
        self._logo_img = self._load_logo(92)
        self._logo_sm = self._load_logo(34)
        self._pin_dialog = None
        self._locker = None
        root.title(f"Aksu Kütüphane  •  {pc}")
        root.configure(bg=BG)
        if not self.client:
            root.bind("<Escape>", lambda _: root.destroy())
        else:
            root.protocol("WM_DELETE_WINDOW", self.open_admin_pin)
            root.bind("<Control-Shift-Alt-F12>", lambda _: self.open_admin_pin())
            self._locker = KeyboardLocker(
                on_emergency_shortcut=lambda: root.after(0, self.open_admin_pin)
            )
            self._locker.set_locked(True)
        self._update_wall_clock()
        self.render()
        self.poll()

    def _load_logo(self, size):
        if not _LOGO_PATH.exists():
            return None
        try:
            from PIL import Image, ImageTk

            img = Image.open(_LOGO_PATH).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img, master=self.root)
        except Exception:
            try:
                return tk.PhotoImage(file=str(_LOGO_PATH), master=self.root)
            except Exception:
                return None

    def _update_wall_clock(self):
        now = datetime.datetime.now()
        t_str = now.strftime("%H:%M")
        d_str = f"{_TR_DAYS[now.weekday()]}, {now.day} {_TR_MONTHS[now.month]} {now.year}"
        if self.wall_clock.get() != t_str:
            self.wall_clock.set(t_str)
        if self.wall_date.get() != d_str:
            self.wall_date.set(d_str)

    def open_admin_pin(self):
        if not self.client:
            self.root.destroy()
            return
        if self._pin_dialog and self._pin_dialog.winfo_exists():
            self._pin_dialog.lift()
            return
        win = tk.Toplevel(self.root, bg=CARD, padx=24, pady=20)
        win.title("Yönetici Çıkışı")
        win.attributes("-topmost", True)
        label(win, "ACİL YÖNETİCİ ÇIKIŞI", 11, CYAN, True).pack(anchor="w")
        label(win, "Kilit ekranından çıkmak için yönetici PIN kodunu girin.", 10, MUTED).pack(
            anchor="w", pady=(4, 10)
        )
        pin_entry = tk.Entry(
            win,
            show="•",
            bg=FIELD,
            fg=INK,
            insertbackground=CYAN,
            relief="flat",
            font=("Segoe UI", 14),
            width=18,
            highlightthickness=1,
            highlightbackground=FIELD,
            highlightcolor=CYAN,
        )
        pin_entry.pack(fill="x", ipady=6)
        err_var = tk.StringVar(win)
        label(win, "", 10, "#ff8585", textvariable=err_var).pack(anchor="w", pady=(6, 0))

        def _show_admin_actions():
            for child in win.winfo_children():
                child.destroy()
            win.title("Yönetici Acil Menüsü")
            label(win, "YÖNETİCİ ACİL MENÜSÜ", 13, CYAN, True).pack(anchor="w", pady=(0, 8))
            label(win, "Yapmak istediğiniz işlemi seçin:", 10, MUTED).pack(anchor="w", pady=(0, 12))

            def _exit_kiosk():
                write_clean_exit_flag()
                if self._locker:
                    self._locker.stop()
                set_taskbar_visible(True)
                win.destroy()
                self.root.destroy()

            def _switch_admin():
                import subprocess
                write_clean_exit_flag()
                if self._locker:
                    self._locker.stop()
                set_taskbar_visible(True)
                subprocess.Popen(["shutdown", "/l"], creationflags=0x08000000)

            def _restart_pc():
                import subprocess
                write_clean_exit_flag()
                subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=0x08000000)

            def _shutdown_pc():
                import subprocess
                write_clean_exit_flag()
                subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=0x08000000)

            button(win, "Masaüstüne Geç (Kiosk'tan Çık)", _exit_kiosk, True).pack(fill="x", pady=4)
            button(win, "Yönetici Hesabına Geç (Oturumu Kapat)", _switch_admin).pack(fill="x", pady=4)
            button(win, "Bilgisayarı Yeniden Başlat", _restart_pc).pack(fill="x", pady=4)
            button(win, "Bilgisayarı Kapat", _shutdown_pc).pack(fill="x", pady=4)
            button(win, "İptal", win.destroy).pack(fill="x", pady=(10, 0))

        def _try_exit():
            if verify_emergency_pin(pin_entry.get()):
                _show_admin_actions()
            else:
                err_var.set("Hatalı yönetici PIN kodu.")
                pin_entry.delete(0, "end")

        row = tk.Frame(win, bg=CARD)
        row.pack(fill="x", pady=(10, 0))
        button(row, "İptal", win.destroy).pack(side="left")
        button(row, "Doğrula", _try_exit, True).pack(side="right")
        pin_entry.bind("<Return>", lambda _: _try_exit())
        win.grab_set()
        win.lift()
        pin_entry.focus_force()
        self._pin_dialog = win

    def render(self):
        r, s = self.root, self.session
        self.countdown = None
        for child in r.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        if s.status == "active":
            self.widget()
            return
        if self.client:
            r.attributes("-fullscreen", False)
            r.overrideredirect(True)
            r.attributes("-topmost", True)
            sw = r.winfo_screenwidth()
            sh = r.winfo_screenheight()
            r.geometry(f"{sw}x{sh}+0+0")
            r.lift()
            r.focus_force()
            set_taskbar_visible(False)
            r.after(50, lambda: enforce_kiosk_topmost(r.winfo_id()))
        elif not r.attributes("-fullscreen"):
            r.overrideredirect(False)
            r.attributes("-topmost", False)
            r.attributes("-fullscreen", True)
        header = tk.Frame(r, bg=BG)
        header.pack(fill="x", padx=38, pady=22)
        brand_bar = tk.Frame(header, bg=BG)
        brand_bar.pack(side="left")
        if self._logo_sm:
            tk.Label(brand_bar, image=self._logo_sm, bg=BG, bd=0).pack(side="left", padx=(0, 10))
        label(brand_bar, "AKSU UÇAK BAKIM MTAL   /   KÜTÜPHANE", 13, CYAN, True).pack(side="left")
        status = "ÇEVRİMİÇİ" if self.outbox else "BAĞLANIYOR"
        if not self.client:
            status = "DEMO"
        elif self.denied:
            status = "ERİŞİM REDDEDİLDİ"
        if not self.client:
            button(header, "Çıkış", r.destroy).pack(side="right", padx=(18, 0))
        else:
            button(header, "Yönetici", self.open_admin_pin).pack(side="right", padx=(18, 0))
        label(header, f"●   {status}     /     {self.pc}", 11, MUTED, True).pack(
            side="right"
        )
        panel = tk.Frame(r, bg=BG)
        panel.place(relx=0.5, rely=0.51, anchor="center")
        info = tk.Frame(panel, bg=BG)
        info.pack(side="left", padx=(0, 50))
        hero = tk.Frame(info, bg=BG)
        hero.pack(anchor="w", pady=(0, 18))
        if self._logo_img:
            tk.Label(hero, image=self._logo_img, bg=BG, bd=0).pack(side="left", padx=(0, 18))
        clock_col = tk.Frame(hero, bg=BG)
        clock_col.pack(side="left")
        tk.Label(
            clock_col,
            textvariable=self.wall_clock,
            font=(self.display, 44, "bold"),
            bg=BG,
            fg=INK,
        ).pack(anchor="w")
        label(clock_col, "", 11, CYAN, True, textvariable=self.wall_date).pack(anchor="w")
        label(info, "AKSU UÇAK BAKIM TEKNOLOJİLERİ MTAL", 10, CYAN, True).pack(
            anchor="w"
        )
        title = "Oturum beklemede" if s.status == "paused" else "Hoş geldiniz"
        tk.Label(info, text=title, font=(self.display, 24, "bold"), bg=BG, fg=INK).pack(
            anchor="w", pady=(4, 18)
        )
        label(info, "Kütüphane kuralları", 12, INK, True).pack(anchor="w", pady=(0, 8))
        rules = tk.Text(
            info,
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 11),
            width=44,
            height=10,
            wrap="word",
            spacing3=9,
            bd=0,
            highlightthickness=0,
        )
        rules.pack(side="left")
        scroll = tk.Scrollbar(info, command=rules.yview)
        rules.configure(yscrollcommand=scroll.set)
        rules.insert(
            "1.0",
            "\n".join(
                f"{i:02}   {rule}"
                for i, rule in enumerate(
                    s.rules
                    or (
                        "Bilgisayarı ders, araştırma ve ödev için kullanın.",
                        "Sessiz çalışın ve diğer öğrencilere saygılı olun.",
                        "Süreniz bitmeden dosyalarınızı kaydedin.",
                    ),
                    1,
                )
            ),
        )
        rules.configure(state="disabled")
        scroll.pack(side="left", fill="y")
        card = tk.Frame(panel, bg=CARD, padx=28, pady=25)
        card.pack(side="left")
        if s.status == "paused":
            label(card, "KALAN SÜRE", 10, CYAN, True).pack(anchor="w")
            label(card, "", 26, bold=True, textvariable=self.timer).pack(anchor="w")
            label(card, "Devam etmek için nöbetçiye başvurun.", 11, MUTED).pack(pady=12)
        else:
            label(card, "Oturum iste", 18, bold=True).pack(anchor="w")
            self.number = entry(card, "Okul numarası")
            self.password = entry(card, "Kütüphane şifresi", show="•")
            self.durations(card)
            self.submit = button(card, "Oturum iste    →", self.login, True)
            if self.client and not self.outbox:
                self.submit.configure(state="disabled")
            self.submit.pack(fill="x", pady=(16, 6))
            self.number.bind("<Return>", lambda _: self.password.focus_set())
            self.password.bind("<Return>", lambda _: self.login())
            self.number.focus_set()
        self.feedback_label(card)
        label(r, "Oturum taleplerini nöbetçi onaylar.", 10, MUTED).pack(
            side="bottom", pady=22
        )

    def durations(self, parent):
        self.minutes = tk.IntVar(parent, 40)
        row = tk.Frame(parent, bg=parent["bg"])
        row.pack(fill="x", pady=(12, 0))
        for n in DURATIONS:
            tk.Radiobutton(
                row,
                text=f"{n} dk",
                variable=self.minutes,
                value=n,
                indicatoron=False,
                font=("Segoe UI", 10, "bold"),
                fg=INK,
                bg=FIELD,
                selectcolor="#08687a",
                activebackground="#08687a",
                activeforeground=INK,
                relief="flat",
                pady=6,
                padx=8,
                bd=0,
            ).pack(side="left", expand=True, fill="x", padx=2)

    def feedback_label(self, parent):
        label(
            parent,
            "",
            10,
            AMBER,
            textvariable=self.feedback,
            wraplength=275,
            width=34,
            height=3,
            anchor="w",
        ).pack(fill="x", pady=(5, 0))

    def widget(self):
        r = self.root
        if r.attributes("-fullscreen") or not r.overrideredirect():
            r.attributes("-fullscreen", False)
            r.overrideredirect(True)
            r.attributes("-topmost", True)
        if self.client:
            set_taskbar_visible(True)
        box = tk.Frame(
            r,
            bg=CARD,
            padx=14,
            pady=10,
            highlightbackground=FIELD,
            highlightthickness=1,
        )
        box.pack(fill="both", expand=True)
        bar = tk.Frame(box, bg=CARD)
        bar.pack(fill="x")
        handle = label(bar, f"⠿  {self.pc}", 10, CYAN, True, cursor="fleur")
        handle.pack(side="left")
        handle.bind(
            "<ButtonPress-1>",
            lambda e: setattr(
                self, "offset", (e.x_root - r.winfo_x(), e.y_root - r.winfo_y())
            ),
        )
        handle.bind(
            "<B1-Motion>",
            lambda e: self.position(
                e.x_root - self.offset[0], e.y_root - self.offset[1]
            ),
        )
        self.countdown = label(bar, "", 16, bold=True, textvariable=self.timer, width=9)
        self.countdown.pack(side="left", padx=10)
        self.update_clock(time.monotonic())
        button(bar, "+" if self.mini else "−", self.toggle).pack(side="right")
        if not self.mini:
            if not self.client:
                button(bar, "×", r.destroy).pack(side="right", padx=4)
            label(box, self.session.student or "Aktif oturum", 11, wraplength=270).pack(
                anchor="w", pady=6
            )
            row = tk.Frame(box, bg=CARD)
            row.pack(fill="x")
            if not self.session.unlimited:
                button(
                    row, "Süre iste", lambda: self.open_form("extend_request"), True
                ).pack(side="left")
            if self.session.usb_approved:
                label(row, "", 10, CYAN, True, textvariable=self.usb_timer).pack(
                    side="right"
                )
            else:
                usb_btn = button(
                    row, "USB Yazma İzni İste", lambda: self.open_form("usb_write_request")
                )
                usb_btn.pack(side="right")
                self._bind_tooltip(
                    usb_btn,
                    "USB belleklerden dosya okumak serbesttir.\n"
                    "USB belleğe dosya kopyalamak / yazmak (Write) için\n"
                    "nöbetçiden geçici yazma izni istemelisiniz.\n"
                    "Varsayılan olarak tüm USB sürücüleri salt okunurdur.",
                )
            if self.form:
                if self.form == "extend_request":
                    self.durations(box)
                else:
                    from .usb_guard import list_removable_drives

                    drives = list_removable_drives()
                    default_drv = ", ".join(drives) if drives else "TÜM USB"
                    label(
                        box,
                        "Tüm USB bellekler (D:, E:, F: ...) varsayılan olarak salt okunurdur. "
                        "USB'ye dosya yazmak (Write) için geçici izin isteyin.",
                        9,
                        CYAN,
                        wraplength=270,
                    ).pack(anchor="w", pady=(8, 2))
                    self.drive = entry(box, "USB sürücüleri (tüm USB'ler için izin)", default_drv)
                self.reason = entry(box, "Gerekçe")
                self.reason.focus_set()
                button(box, "Gönder", self.send_form, True).pack(fill="x", pady=(8, 0))
            self.feedback_label(box)
            if not self.client:
                button(
                    box, "Demoyu bitir", lambda: self.message({"type": "session_end"})
                ).pack(fill="x")
        r.update_idletasks()
        r.geometry(f"{box.winfo_reqwidth()}x{box.winfo_reqheight()}")
        self.position(*getattr(self, "pos", (r.winfo_screenwidth(), 20)))

    def position(self, x, y):
        r = self.root
        self.pos = (
            max(0, min(x, r.winfo_screenwidth() - r.winfo_reqwidth() - 12)),
            max(0, min(y, r.winfo_screenheight() - r.winfo_reqheight() - 50)),
        )
        r.geometry(f"+{self.pos[0]}+{self.pos[1]}")

    def _bind_tooltip(self, widget, text):
        tip = {"win": None}

        def _enter(_ev=None):
            if tip["win"] and tip["win"].winfo_exists():
                return
            w = tk.Toplevel(self.root, bg="#0b1219", padx=10, pady=8)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            tk.Label(
                w,
                text=text,
                font=("Segoe UI", 9),
                bg="#0b1219",
                fg=INK,
                justify="left",
                highlightbackground=CYAN,
                highlightthickness=1,
                padx=8,
                pady=6,
            ).pack()
            w.update_idletasks()
            x = min(widget.winfo_rootx(), self.root.winfo_screenwidth() - w.winfo_reqwidth() - 12)
            y = max(12, widget.winfo_rooty() - w.winfo_reqheight() - 8)
            w.geometry(f"+{x}+{y}")
            tip["win"] = w

        def _leave(_ev=None):
            if tip["win"] and tip["win"].winfo_exists():
                tip["win"].destroy()
            tip["win"] = None

        widget.bind("<Enter>", _enter)
        widget.bind("<Leave>", _leave)

    def toggle(self):
        self.mini = not self.mini
        self.form = None
        self.render()

    def open_form(self, kind):
        self.form = None if self.form == kind else kind
        self.render()

    def login(self):
        if self.send(
            "session_request",
            student_no=self.number.get(),
            password=self.password.get(),
            minutes=self.minutes.get(),
        ):
            self.number.delete(0, "end")
            self.password.delete(0, "end")

    def send_form(self):
        data = (
            {"minutes": self.minutes.get()}
            if self.form == "extend_request"
            else {"drive": self.drive.get()}
        )
        if self.send(self.form, reason=self.reason.get(), **data):
            self.form = None
            self.render()

    def send(self, kind, **fields):
        now = time.monotonic()
        try:
            msg = self.session.request(kind, **fields)
        except ValueError as exc:
            self.feedback.set(str(exc))
            return False
        if not self.client:
            self.root.after(200, self.demo, msg)
            return True
        if not self.outbox:
            if not self.denied:
                self.feedback.set("Sunucuya bağlanılıyor…")
            return False
        if self.outbox.full():
            self.feedback.set("Yeniden göndermek için biraz bekleyin.")
            return False
        try:
            self.session.track(msg, now)
        except ValueError as exc:
            self.feedback.set(str(exc))
            return False
        self.outbox.put_nowait(msg)
        self.feedback.set("Gönderiliyor…")
        return True

    def demo(self, msg):
        s = self.session
        if msg["type"] == "usb_write_request":
            self.message(
                {"type": "usb_write_grant", "enabled": True, "duration_minutes": 15}
            )
        else:
            seconds = s.remaining(time.monotonic()) + msg["requested_minutes"] * 60
            self.message(
                {
                    "type": "session_state",
                    "status": "active",
                    "student_name": "Demo Öğrenci",
                    "session_id": 1,
                    "remaining_seconds": seconds,
                    "usb_write_enabled": s.usb_approved,
                }
            )

    def announce(self, msg):
        if self.notice and self.notice.winfo_exists():
            self.notice.destroy()
        self.notice = win = tk.Toplevel(self.root, bg=CARD, padx=24, pady=18)
        win.title("Kütüphane duyurusu")
        win.attributes("-topmost", True)
        color = CYAN if msg.get("level") == "info" else AMBER
        label(
            win,
            clean(msg.get("title"), 80) or "Duyuru",
            15,
            color,
            True,
            wraplength=450,
        ).pack(anchor="w")
        label(win, clean(msg.get("body"), 600), 12, wraplength=450).pack(pady=14)
        button(win, "Tamam", win.destroy, True).pack(fill="x")
        if msg.get("sound") is True:
            win.bell()

    def message(self, msg):
        if msg.get("type") == "show_message":
            self.announce(msg)
            return
        if msg.get("type") == "screen_watch_start":
            self.show_watch_banner(msg)
            return
        if msg.get("type") == "screen_watch_stop":
            self.hide_watch_banner()
            return
        if msg.get("type") == "dismiss_tamper":
            self.dismiss_tamper()
            return
        before = (self.session.status, self.session.session_id)
        feedback = self.session.apply(msg, time.monotonic())
        if msg.get("type") == "request_result":
            if feedback:
                self.feedback.set(feedback)
                if self.mini:
                    self.toggle()
            return
        self.feedback.set(feedback)
        if before != (self.session.status, self.session.session_id):
            self.mini = False
            if self.notice and self.notice.winfo_exists():
                self.notice.destroy()
        if feedback:
            self.mini = False
        self.form = None
        locker = getattr(self, "_locker", None)
        if locker is None:
            self._locker = KeyboardLocker()
            locker = self._locker
        if self.client:
            locker.set_locked(self.session.status != "active")
        self.render()

    def show_watch_banner(self, msg):
        self.hide_watch_banner()
        win = tk.Toplevel(self.root, bg="#181209", padx=28, pady=16)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.attributes("-alpha", 0.90)
        except tk.TclError:
            pass
        banner = clean(msg.get("banner_text"), 120) or "EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR"
        op = clean(msg.get("operator"), 60) or "Nöbetçi"
        label(win, banner, 16, AMBER, True).pack()
        label(win, f"İzleyen: {op} — Şeffaf canlı izleme aktif.", 11, INK).pack(pady=(4, 0))
        win.update_idletasks()
        w = max(560, win.winfo_reqwidth())
        sw = win.winfo_screenwidth()
        win.geometry(f"{w}x{win.winfo_reqheight()}+{(sw - w) // 2}+20")
        self._watch_banner = win

    def hide_watch_banner(self):
        b = getattr(self, "_watch_banner", None)
        if b and b.winfo_exists():
            b.destroy()
        self._watch_banner = None

    def show_tamper(self, detail=""):
        cur = getattr(self, "_tamper_overlay", None)
        if cur:
            cur.close()
        self._tamper_overlay = TamperOverlay(
            self.root,
            student_name=self.session.student or "",
            detail=detail,
            on_dismiss=lambda: setattr(self, "_tamper_overlay", None),
        )

    def dismiss_tamper(self):
        cur = getattr(self, "_tamper_overlay", None)
        if cur:
            cur.close()
            self._tamper_overlay = None

    def poll(self):
        if self.client:
            for _ in range(32):
                try:
                    event, data = self.client.events.get_nowait()
                except queue.Empty:
                    break
                if event == "online":
                    self.outbox = data
                elif event in ("offline", "denied"):
                    self.denied = event == "denied"
                    self.outbox = None
                    self.message({"type": "session_end", "reason": data})
                elif event == "sent":
                    self.feedback.set(
                        f"{REQUEST_NAMES[data]} talebi gönderildi. Nöbetçi onayı bekleniyor."
                    )
                elif event == "vault_status":
                    self.feedback.set(str(data))
                else:
                    self.message(data)
        now = time.monotonic()
        was_approved = self.session.usb_approved
        expired = self.session.tick(now)
        if expired:
            self.message({"type": "session_end", "reason": expired})
        elif was_approved != self.session.usb_approved:
            self.feedback.set("USB izni sona erdi.")
            self.render()
        if self.client:
            is_locked = self.session.status != "active"
            self.client.locked = is_locked
            if is_locked:
                self._enforce_tick = getattr(self, "_enforce_tick", 0) + 1
                if self._enforce_tick % 2 == 0:
                    pin_open = self._pin_dialog is not None and self._pin_dialog.winfo_exists()
                    tamper_open = getattr(self, "_tamper_overlay", None) is not None
                    if not pin_open and not tamper_open:
                        try:
                            enforce_kiosk_topmost(self.root.winfo_id())
                        except Exception:
                            pass
                    else:
                        set_taskbar_visible(False)
        self._update_wall_clock()
        self.update_clock(now)
        self.root.after(150, self.poll)

    def update_clock(self, now):
        clock = self.session.clock(now)
        if self.timer.get() != clock:
            self.timer.set(clock)
        self.usb_timer.set(self.session.usb_clock(now))
        if self.countdown:
            left = self.session.remaining(now)
            color = (
                INK
                if self.session.unlimited or left > 300
                else AMBER
                if left > 60
                else "#ff8585"
            )
            if self.countdown["fg"] != color:
                self.countdown.configure(fg=color)
