# CONTEXT: Displays furnace production and MQTT freshness from the coursework subscriber.
from collections import deque
from queue import Empty
import time
import tkinter as tk


BACKGROUND = "#101820"
PANEL = "#192731"
RULE = "#334851"
TEXT = "#f4f7f9"
MUTED = "#b3c4cb"
AMBER = "#ffb46a"
GREEN = "#89d6bd"
TICKS_PER_SECOND = 20
HISTORY_SECONDS = 30


class FurnaceMonitor:
    def __init__(self, window, demo, topic, stale_seconds):
        self.window = window
        self.demo = demo
        self.stale_seconds = stale_seconds
        self.latest = None
        self.history = deque()
        self.failure = None

        window.title("Ipar 4.0 | Furnace Monitor")
        window.configure(bg=BACKGROUND)
        body = tk.Frame(window, bg=BACKGROUND, padx=20, pady=14)
        body.pack(fill="both", expand=True)

        def label(parent, text, size, color=TEXT, bold=False):
            return tk.Label(parent, text=text, anchor="w", bg=parent["bg"], fg=color,
                            font=("Segoe UI", size, "bold" if bold else "normal"), bd=0)

        header = tk.Frame(body, bg=BACKGROUND)
        header.pack(fill="x")
        label(header, "Furnace Monitor", 20, bold=True).pack(side="left")
        self.link = label(header, "Waiting for MQTT", 11, MUTED, True)
        self.link.pack(side="right")

        self.state = label(body, "Waiting for first sample", 15, AMBER, True)
        self.state.pack(anchor="w", pady=(8, 0))
        self.recipe = label(body, "Recipe progress  —", 11)
        self.recipe.pack(anchor="w", pady=(2, 4))
        track = tk.Frame(body, bg=RULE, height=8)
        track.pack(fill="x", pady=(2, 12))
        self.progress = tk.Frame(track, bg=AMBER)
        self.progress.place(x=0, y=0, relheight=1, relwidth=0)

        stock = tk.Frame(body, bg=PANEL, padx=10, pady=7)
        stock.pack(fill="x")
        self.counters = {}
        for column, (key, title) in enumerate((
            ("input_count", "Ore in slot"), ("coal_count", "Coal in slot"),
            ("output_count", "Ingots in slot"), ("fuel_ticks", "Burn time left"),
        )):
            stock.columnconfigure(column, weight=1, uniform="stock")
            label(stock, title, 10, MUTED).grid(row=0, column=column, sticky="w", padx=3)
            value = label(stock, "—", 15, bold=True)
            value.grid(row=1, column=column, sticky="w", padx=3)
            self.counters[key] = value

        chart_head = tk.Frame(body, bg=BACKGROUND)
        chart_head.pack(fill="x", pady=(12, 3))
        label(chart_head, "Recipe progress", 11, bold=True).pack(side="left")
        label(chart_head, f"Last {HISTORY_SECONDS} s", 10, MUTED).pack(side="right")
        self.chart = tk.Canvas(body, height=60, bg=PANEL, bd=0, highlightthickness=0)
        self.chart.pack(fill="x")
        self.freshness = label(body, "Last message  —", 11, MUTED)
        self.freshness.pack(anchor="w", pady=(9, 0))
        label(body, f"{topic}   ·   QoS 1", 10, MUTED).pack(anchor="w")
        self.error = label(body, "", 10, AMBER)
        self.button = tk.Button(body, text="Pause telemetry bridge", command=self.toggle,
                                bg=RULE, fg=TEXT, activebackground="#45616c", activeforeground=TEXT,
                                font=("Segoe UI", 10), relief="flat", padx=12, pady=4,
                                highlightthickness=1, highlightbackground=RULE, highlightcolor=GREEN)
        self.button.pack(anchor="w", pady=(8, 1))

        window.update_idletasks()
        window.minsize(max(460, window.winfo_reqwidth()), window.winfo_reqheight())
        window.geometry("+45+60")
        self.refresh()

    def toggle(self):
        if self.demo.paused.is_set():
            self.demo.paused.clear()
            self.button.configure(text="Pause telemetry bridge")
        else:
            self.demo.paused.set()
            self.button.configure(text="Resume telemetry bridge")

    def draw_history(self, now):
        while self.history and self.history[0][0] < now - HISTORY_SECONDS:
            self.history.popleft()
        chart = self.chart
        chart.delete("all")
        left, right = 42, max(43, chart.winfo_width() - 6)
        top, bottom = 9, 49
        for y, level in ((top, "100%"), (bottom, "0%")):
            chart.create_text(left - 5, y, text=level, anchor="e", fill=MUTED, font=("Segoe UI", 8))
            chart.create_line(left, y, right, y, fill=RULE)
        previous = None
        for arrived, percent in self.history:
            if percent is None:
                previous = None
                continue
            x = right - (now - arrived) * (right - left) / HISTORY_SECONDS
            y = bottom - percent * (bottom - top) / 100
            if previous is not None and arrived - previous[0] < self.stale_seconds:
                chart.create_line(previous[1], previous[2], x, previous[2], x, y,
                                  fill=AMBER, width=2)
            else:
                chart.create_oval(x-1, y-1, x+1, y+1, fill=AMBER, outline="")
            previous = arrived, x, y

    def refresh(self):
        while True:
            try:
                self.latest = self.demo.messages.get_nowait()
            except Empty:
                break
            arrived, frame = self.latest
            total = frame["recipe_ticks"]
            percent = min(100, 100 * frame["progress_ticks"] / total) if total else None
            self.history.append((arrived, percent))
            self.progress.place_configure(relwidth=percent / 100 if percent is not None else 0)
            if total:
                progress = frame["progress_ticks"]
                recipe = f"Recipe progress  {percent:.1f}%   ·   {progress} / {total} ticks"
                if frame["state"] == "Smelting":
                    seconds = max(0, total - progress) / TICKS_PER_SECOND
                    recipe += f"   ·   {seconds:.1f} s of work left"
            else:
                recipe = "No active recipe"
            self.recipe.configure(text=recipe)
            for key, value in self.counters.items():
                number = frame[key]
                value.configure(text=f"{number / TICKS_PER_SECOND:.1f} s" if key == "fuel_ticks"
                                else str(number))

        try:
            self.failure = self.demo.failure.get_nowait()
            self.error.configure(text=self.failure)
            self.error.pack(before=self.button, anchor="w")
        except Empty:
            pass

        now = time.monotonic()
        if self.latest is not None:
            arrived, frame = self.latest
            age = now - arrived
            stale = age >= self.stale_seconds or self.failure is not None
            self.link.configure(text="Telemetry unavailable" if stale else "MQTT live",
                                fg=AMBER if stale else GREEN)
            prefix = "Last known state  ·  " if stale else ""
            self.state.configure(text=prefix + frame["state"], fg=MUTED if stale else AMBER)
            self.freshness.configure(text=f"Last message  {age:.1f} s ago   ·   Simulation tick  {frame['tick']}")
        elif self.failure is not None:
            self.link.configure(text="Telemetry unavailable", fg=AMBER)
        self.draw_history(now)
        self.window.after(100, self.refresh)
