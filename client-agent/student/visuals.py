"""Shared LUMOS palette and scalable Tk illustrations."""

import tkinter as tk

BG, CARD, FIELD = "#0e0f12", "#181a1f", "#262a31"
INK, MUTED, CYAN, AMBER = "#f1f3f5", "#afb7c4", "#19c8e6", "#ffbf65"
GREEN, RED, LINE = "#4cd6aa", "#ff8585", "#30343c"


def brand(parent):
    bar = tk.Frame(parent, bg=parent["bg"])
    logo = tk.Canvas(bar, bg=bar["bg"], width=42, height=40, highlightthickness=0)
    logo.pack(side="left", padx=(0, 10))
    # Folded pages form the wings of an aircraft.
    for side in (-1, 1):
        logo.create_polygon(
            21,
            34,
            21 + side * 18,
            25,
            21 + side * 18,
            9,
            21 + side * 2,
            18,
            fill=CYAN if side == -1 else "#087e99",
        )
        logo.create_line(21, 36, 21 + side * 18, 28, fill=CYAN, width=2)
    logo.create_polygon(21, 3, 29, 19, 21, 15, 13, 19, fill=INK)
    tk.Label(
        bar, text="AKSU", fg=INK, bg=bar["bg"], font=("Segoe UI", 14, "bold")
    ).pack(side="left")
    tk.Label(
        bar,
        text="  /  KÜTÜPHANE",
        fg=MUTED,
        bg=bar["bg"],
        font=("Segoe UI", 11, "bold"),
    ).pack(side="left")
    return bar


def route(parent):
    """Draw a compact flight path above the library rules."""
    art = tk.Canvas(parent, bg=parent["bg"], width=400, height=78, highlightthickness=0)
    for x in range(5, 398, 16):
        for y in range(5, 76, 16):
            art.create_line(x, y, x + 2, y, fill="#303840", width=2)
    art.create_line(
        12,
        58,
        75,
        4,
        152,
        29,
        210,
        73,
        288,
        43,
        337,
        26,
        fill="#168aa1",
        smooth=True,
        splinesteps=32,
        width=2,
        dash=(5, 5),
    )
    for radius, color in ((9, "#173b44"), (4, CYAN)):
        art.create_oval(
            12 - radius, 58 - radius, 12 + radius, 58 + radius, fill=color, outline=""
        )
    art.create_polygon(
        381,
        12,
        361,
        23,
        355,
        46,
        349,
        48,
        350,
        26,
        339,
        30,
        336,
        38,
        331,
        39,
        332,
        28,
        324,
        20,
        329,
        18,
        338,
        22,
        348,
        18,
        332,
        4,
        339,
        2,
        361,
        14,
        376,
        10,
        fill=CYAN,
    )
    return art


class TimeBar(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=1, height=4, bg=LINE, highlightthickness=0)
        self.ratio = 1.0
        self.fill = self.create_rectangle(0, 0, 1, 4, width=0, fill=CYAN)
        self.bind("<Configure>", self.resize)

    def resize(self, event=None):
        self.coords(self.fill, 0, 0, round(self.winfo_width() * self.ratio), 4)

    def show(self, ratio, color):
        self.ratio = max(0, min(1, ratio))
        self.itemconfigure(self.fill, fill=color)
        self.resize()
