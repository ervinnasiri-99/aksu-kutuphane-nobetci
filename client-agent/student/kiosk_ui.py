"""Student window. All Tk operations stay on the main thread."""

import queue
import time
import tkinter as tk
from tkinter import font

from student.session import DURATIONS, REQUEST_NAMES, Session, clean

from .visuals import (
    AMBER,
    BG,
    CARD,
    CYAN,
    FIELD,
    GREEN,
    INK,
    LINE,
    MUTED,
    RED,
    TimeBar,
    brand,
    route,
)

DEFAULT_RULES = (
    "Bilgisayarı ders, araştırma ve ödev için kullanın.",
    "Sessiz çalışın ve diğer öğrencilere saygılı olun.",
    "Süreniz bitmeden dosyalarınızı kaydedin.",
)


def rules_view(parent, rules, height):
    box = tk.Frame(parent, bg=parent["bg"])
    text = tk.Text(
        box,
        bg=box["bg"],
        fg=MUTED,
        font=("Segoe UI", 11),
        width=46,
        height=height,
        wrap="word",
        spacing3=7,
        bd=0,
        highlightthickness=0,
        cursor="arrow",
        takefocus=True,
    )
    text.tag_configure("index", foreground=CYAN, font=("Consolas", 11, "bold"))
    text.tag_configure("rule", lmargin2=33)
    for i, rule in enumerate(rules or DEFAULT_RULES, 1):
        if i > 1:
            text.insert("end", "\n")
        text.insert("end", f"{i:02}  ", "index")
        text.insert("end", rule, "rule")
    text.configure(state="disabled")
    scroll = tk.Scrollbar(box, command=text.yview, width=12)

    def scroll_state(start, end):
        if float(start) == 0 and float(end) >= 1:
            scroll.pack_forget()
        elif not scroll.winfo_manager():
            scroll.pack(side="right", fill="y")
        scroll.set(start, end)

    text.configure(yscrollcommand=scroll_state)
    text.pack(side="left", fill="both", expand=True)
    return box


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


def entry(parent, caption, value=""):
    label(parent, caption, 10, MUTED).pack(anchor="w", pady=(10, 4))
    field = tk.Entry(
        parent,
        bg=FIELD,
        fg=INK,
        insertbackground=CYAN,
        relief="flat",
        font=("Segoe UI", 13),
        width=16,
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
        self.clock = tk.StringVar(root)
        self.progress = None
        self.poll_id = None
        self.retry_setup = False
        self.request_buttons = {}
        self.announcement_log = []
        self.usb_timer = tk.StringVar(root)
        self.countdown = None
        self.notice = None
        root.title(f"Aksu Kütüphane  •  {pc}")
        root.configure(bg=BG)
        root.bind("<Escape>", lambda _: root.destroy())
        self.render()
        self.poll()

    def render(self):
        r, s = self.root, self.session
        self.countdown = None
        self.progress = None
        self.request_buttons.clear()
        for child in r.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        if s.status == "active":
            self.widget()
            return
        if not r.attributes("-fullscreen"):
            r.overrideredirect(False)
            r.attributes("-topmost", False)
            r.attributes("-fullscreen", True)
        compact = r.winfo_screenwidth() < 940 or r.winfo_screenheight() < 640
        header = tk.Frame(r, bg=BG)
        header.pack(fill="x", padx=22 if compact else 44, pady=12 if compact else 22)
        brand(header).pack(side="left")
        button(header, "Çıkış", r.destroy).pack(side="right", padx=(16, 0))
        status, color = "Çevrimiçi", GREEN
        if not self.client:
            status, color = "Demo", CYAN
        elif self.denied:
            status, color = "Erişim reddedildi", RED
        elif not self.outbox:
            status, color = "Bağlanıyor", AMBER
        label(header, f"●  {status}", 10, color, True).pack(side="right")
        tk.Frame(r, height=1, bg=LINE).pack(fill="x")

        footer = tk.Frame(r, bg=BG)
        footer.pack(
            side="bottom",
            fill="x",
            padx=24 if compact else 44,
            pady=12 if compact else 20,
        )
        label(footer, "", 11, MUTED, True, textvariable=self.clock).pack(side="right")
        if compact:
            button(footer, "Kütüphane kuralları", self.show_rules).pack(side="left")
        else:
            label(footer, "Aksu Uçak Bakım Teknolojileri MTAL", 10, MUTED).pack(
                side="left"
            )
        if self.client and not self.outbox:
            button(footer, "Bağlantı ayarları", self.reconfigure).pack(
                side="right", padx=12
            )

        self.panel = panel = tk.Frame(r, bg=BG)
        panel.pack(expand=True)
        if not compact:
            info = tk.Frame(panel, bg=BG)
            info.pack(side="left", padx=(0, 64))
            route(info).pack(anchor="w", pady=(0, 12))
            title = "Kısa bir mola" if s.status == "paused" else "Hoş geldiniz"
            tk.Label(
                info, text=title, font=(self.display, 30, "bold"), bg=BG, fg=INK
            ).pack(anchor="w")
            label(info, "Kütüphane kuralları", 12, INK, True).pack(
                anchor="w", pady=(20, 10)
            )
            rules_view(info, s.rules, 9).pack(anchor="w", fill="x")

        card = tk.Frame(
            panel,
            bg=CARD,
            padx=22 if compact else 32,
            pady=14 if compact else 26,
            highlightbackground=LINE,
            highlightthickness=1,
        )
        card.pack(side="left")
        label(card, f"BİLGİSAYAR    /    {self.pc}", 10, CYAN, True).pack(anchor="w")
        if s.status == "paused":
            label(card, "Oturum duraklatıldı", 18, bold=True).pack(
                anchor="w", pady=(4, 16)
            )
            label(card, "Kalan süre", 11, MUTED).pack(anchor="w")
            label(card, "", 26, bold=True, textvariable=self.timer).pack(anchor="w")
            label(card, "Devam etmek için nöbetçiye başvurun.", 11, MUTED).pack(pady=12)
        else:
            label(card, "Öğrenci girişi", 19, bold=True).pack(anchor="w", pady=(3, 2))
            self.number = entry(card, "Okul numarası")
            self.durations(card)
            self.submit = button(card, "Oturum iste    →", self.login, True)
            if self.client and not self.outbox:
                self.submit.configure(state="disabled", text="Bağlantı bekleniyor")
                if self.denied:
                    self.submit.configure(text="Bağlantı reddedildi")
                self.number.configure(state="disabled")
            else:
                self.request_buttons["session_request"] = (
                    self.submit,
                    "Oturum iste    →",
                )
            self.submit.pack(fill="x", pady=(16, 4))
            self.number.bind("<Return>", lambda _: self.login())
            self.number.focus_set()
        if not self.feedback.get() and s.status == "locked":
            self.feedback.set(
                "Talepler demoda otomatik onaylanır."
                if not self.client
                else "Talebinizi nöbetçi onayladığında oturum başlar."
                if self.outbox
                else "Sunucudan yanıt bekleniyor…"
            )
        self.feedback_label(card)
        self.update_clock(time.monotonic())

    def show_rules(self):
        win = self.dialog("Kütüphane kuralları")
        rules_view(win, self.session.rules, 12).pack(fill="both", expand=True, pady=15)
        button(win, "Kapat", win.destroy, True).pack(fill="x")

    def durations(self, parent):
        label(parent, "Süre seçin", 10, MUTED).pack(anchor="w", pady=(12, 0))
        self.minutes = tk.IntVar(parent, 40)
        row = tk.Frame(parent, bg=parent["bg"])
        row.pack(fill="x", pady=(4, 0))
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
        button(bar, "+" if self.mini else "−", self.toggle).pack(side="right")
        if not self.session.unlimited:
            self.progress = TimeBar(box)
            self.progress.pack(fill="x", pady=(9, 0))
        self.update_clock(time.monotonic())
        if not self.mini:
            button(bar, "×", r.destroy).pack(side="right", padx=4)
            label(box, self.session.student or "Aktif oturum", 11, wraplength=270).pack(
                anchor="w", pady=6
            )
            row = tk.Frame(box, bg=CARD)
            row.pack(fill="x")
            if not self.session.unlimited:
                extend = button(
                    row, "Süre iste", lambda: self.open_form("extend_request"), True
                )
                extend.pack(side="left")
                self.request_buttons["extend_request"] = (extend, "Süre iste")
            if self.session.usb_approved:
                label(row, "", 10, CYAN, True, textvariable=self.usb_timer).pack(
                    side="right"
                )
            else:
                usb = button(
                    row, "USB izni iste", lambda: self.open_form("usb_write_request")
                )
                usb.pack(side="right")
                self.request_buttons["usb_write_request"] = (usb, "USB izni iste")
            if self.form:
                if self.form == "extend_request":
                    self.durations(box)
                else:
                    self.drive = entry(box, "USB sürücüsü", "E:")
                self.reason = entry(box, "Gerekçe")
                self.reason.focus_set()
                self.reason.bind("<Return>", lambda _: self.send_form())
                button(box, "Gönder", self.send_form, True).pack(fill="x", pady=(8, 0))
            self.feedback_label(box)
            self.history_button = button(box, self.history_title(), self.history)
            self.history_button.pack(fill="x", pady=(0, 6))
            self.update_pending(time.monotonic())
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

    def toggle(self):
        draft = self.draft() if not self.mini else getattr(self, "saved_draft", None)
        self.mini = not self.mini
        self.saved_draft = draft if self.mini else None
        self.form = None
        self.render_draft(None if self.mini else draft)

    def draft(self):
        if not self.form:
            return None
        choice = (
            self.minutes.get() if self.form == "extend_request" else self.drive.get()
        )
        return self.form, self.reason.get(), choice

    def render_draft(self, draft):
        if draft:
            kind, reason, choice = draft
            if (kind == "extend_request" and self.session.unlimited) or (
                kind == "usb_write_request" and self.session.usb_approved
            ):
                draft = None
        self.form = draft[0] if draft else None
        self.render()
        if draft:
            self.reason.insert(0, reason)
            if kind == "extend_request":
                self.minutes.set(choice)
            else:
                self.drive.delete(0, "end")
                self.drive.insert(0, choice)

    def open_form(self, kind):
        self.form = None if self.form == kind else kind
        self.render()

    def login(self):
        if self.send(
            "session_request", student_no=self.number.get(), minutes=self.minutes.get()
        ):
            self.number.delete(0, "end")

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
        self.update_pending(now)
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

    def dialog(self, title):
        if self.notice and self.notice.winfo_exists():
            self.notice.destroy()
        self.notice = win = tk.Toplevel(self.root, bg=CARD, padx=24, pady=18)
        win.title(title)
        win.attributes("-topmost", True)
        win.bind("<Escape>", lambda _: win.destroy())
        label(win, title, 15, CYAN, True, wraplength=450).pack(anchor="w")
        return win

    def history_title(self):
        return f"Duyurular   ({len(self.announcement_log)})"

    def history(self):
        win = self.dialog("Oturum duyuruları")
        messages = tk.Text(
            win,
            width=46,
            height=14,
            bg=CARD,
            fg=INK,
            wrap="word",
            font=("Segoe UI", 11),
            bd=0,
            highlightthickness=0,
        )
        messages.pack(fill="both", expand=True, pady=12)
        messages.tag_configure("title", foreground=CYAN, font=("Segoe UI", 11, "bold"))
        for stamp, title, body in reversed(self.announcement_log):
            messages.insert("end", f"{stamp}    {title}\n", "title")
            messages.insert("end", body + "\n\n")
        if not self.announcement_log:
            messages.insert("end", "Bu oturumda henüz duyuru yok.")
        messages.configure(state="disabled")
        button(win, "Kapat", win.destroy, True).pack(fill="x")

    def announce(self, msg):
        title, body = (
            clean(msg.get("title"), 80) or "Duyuru",
            clean(msg.get("body"), 600),
        )
        if self.session.session_id is not None:
            self.announcement_log.append((time.strftime("%H:%M"), title, body))
            self.announcement_log = self.announcement_log[-10:]
            if self.session.status == "active" and not self.mini:
                self.history_button.configure(text=self.history_title())
        win = self.dialog(title)
        color = INK if msg.get("level") == "info" else AMBER
        label(win, body, 12, color, wraplength=450).pack(pady=14)
        button(win, "Tamam", win.destroy, True).pack(fill="x")
        if msg.get("sound") is True:
            win.bell()

    def message(self, msg):
        if msg.get("type") == "show_message":
            self.announce(msg)
            return
        before = (self.session.status, self.session.session_id)
        draft = self.draft() if not self.mini else getattr(self, "saved_draft", None)
        typed = None
        if before[0] == "locked" and msg.get("type") == "session_state":
            typed = self.number.get(), self.minutes.get()
        feedback = self.session.apply(msg, time.monotonic())
        if msg.get("type") == "request_result":
            if feedback:
                self.feedback.set(feedback)
                if self.mini:
                    self.toggle()
                self.update_pending(time.monotonic())
            return
        changed = before != (self.session.status, self.session.session_id)
        ended = msg.get("type") == "session_end"
        if feedback or changed or ended:
            self.feedback.set(feedback)
            self.mini = False
        if changed or ended:
            draft = self.saved_draft = None
            if self.notice and self.notice.winfo_exists():
                self.notice.destroy()
        if before[1] != self.session.session_id or ended:
            self.announcement_log.clear()
        self.render_draft(draft if not self.mini else None)
        if typed and not changed and self.outbox:
            self.number.insert(0, typed[0])
            self.minutes.set(typed[1])

    def reconfigure(self):
        if self.outbox or not self.client:
            return
        self.client.stopped.set()
        self.retry_setup = True
        if self.poll_id:
            self.root.after_cancel(self.poll_id)
        self.root.quit()

    def leave(self):
        """Return the existing Tk interpreter to a normal setup window."""
        root = self.root
        root.unbind("<Escape>")
        root.attributes("-fullscreen", False)
        root.attributes("-topmost", False)
        root.overrideredirect(False)
        for child in root.winfo_children():
            child.destroy()
        root.geometry("")
        root.update_idletasks()

    def poll(self):
        if self.client:
            for _ in range(32):
                try:
                    event, data = self.client.events.get_nowait()
                except queue.Empty:
                    break
                if event == "online":
                    self.outbox = data
                    self.denied = False
                    self.feedback.set("")
                elif event in ("offline", "denied"):
                    self.denied = event == "denied"
                    self.outbox = None
                    self.message({"type": "session_end", "reason": data})
                elif event == "sent":
                    self.feedback.set(
                        f"{REQUEST_NAMES[data]} talebi gönderildi. Nöbetçi onayı bekleniyor."
                    )
                else:
                    self.message(data)
        now = time.monotonic()
        was_approved = self.session.usb_approved
        expired = self.session.tick(now)
        if expired:
            self.message({"type": "session_end", "reason": expired})
        elif was_approved != self.session.usb_approved:
            self.feedback.set("USB izni sona erdi.")
            self.render_draft(self.draft())
        if self.client:
            self.client.locked = self.session.status != "active"
        self.update_clock(now)
        self.poll_id = self.root.after(200, self.poll)

    def update_pending(self, now):
        for kind, (control, caption) in self.request_buttons.items():
            wait = self.session.retry_in(kind, now)
            title = f"Bekle {wait} sn" if wait else caption
            if control["text"] != title:
                control.configure(text=title, state="disabled" if wait else "normal")

    def update_clock(self, now):
        wall = time.strftime("%H:%M")
        if self.clock.get() != wall:
            self.clock.set(wall)
        self.update_pending(now)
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
                else RED
            )
            if self.progress:
                self.progress.show(
                    left / max(1, self.session.budget), CYAN if color == INK else color
                )
            if self.countdown["fg"] != color:
                self.countdown.configure(fg=color)
