"""Animated Plinko game for the local Silesian Casino desktop app."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from fractions import Fraction
import math
import random
import time
import tkinter as tk
from tkinter import ttk

from blackjack import BG, GOLD, MUTED, WHITE, format_amount
from audio_effects import play_effect
from loading_screen import show_loading_screen


PANEL = "#11182b"
PANEL_DARK = "#0b1120"
EDGE = "#293653"
CYAN = "#56e6d3"
BLUE = "#6aa8ff"
SOFT = "#a9b6d2"
GREEN = "#71e6b2"
RED = "#fb6678"
RTP = Fraction(97, 100)
RISK_ALPHA = {"NISKIE": 0.20, "ŚREDNIE": 0.48, "WYSOKIE": 0.80}
BET_PRESETS = (10, 20, 50, 100, 200, 500, 1000, 2500, 5000, 10000)
MAX_ACTIVE_BALLS = 250
STEP_DURATION_MS = 240
ANIMATION_TICK_MS = 30


def parse_stake(text: str) -> int:
    try:
        value = Decimal(str(text).strip().replace(" ", "").replace(",", "."))
    except InvalidOperation as error:
        raise ValueError("Podaj prawidłową stawkę w złotych.") from error
    if not value.is_finite() or value <= 0:
        raise ValueError("Stawka musi być dodatnią, skończoną kwotą.")
    cents = value * 100
    if cents != cents.to_integral_value():
        raise ValueError("Stawka może mieć najwyżej dwa miejsca po przecinku.")
    return int(cents)


def landing_probabilities(rows: int) -> list[Fraction]:
    """Probability of each of the rows+1 pockets in a fair peg pyramid."""
    if not 8 <= int(rows) <= 16:
        raise ValueError("Plinko obsługuje od 8 do 16 rzędów.")
    return [Fraction(math.comb(rows, pocket), 2**rows) for pocket in range(rows + 1)]


def multipliers_for(rows: int, risk: str) -> list[int]:
    """Return symmetric multipliers in cents, normalized to 97% theoretical RTP.

    The probability for pocket k is binomial(rows, k) / 2**rows. A risk
    exponent shapes how strongly payouts favor rare edge pockets; normalization
    keeps the expected gross return at the configured RTP before cent rounding.
    """
    if risk not in RISK_ALPHA:
        raise ValueError("Nieznany poziom ryzyka.")
    probabilities = [float(p) for p in landing_probabilities(rows)]
    alpha = RISK_ALPHA[risk]
    normalizer = sum(probability ** (1 - alpha) for probability in probabilities)
    return [max(1, int(math.floor(float(RTP) * probability ** (-alpha) / normalizer * 100 + .5)))
            for probability in probabilities]


def payout_cents(stake_cents: int, multiplier_cents: int) -> int:
    amount = Fraction(stake_cents * multiplier_cents, 100)
    return (2 * amount.numerator + amount.denominator) // (2 * amount.denominator)


def fmt_multiplier(value: int) -> str:
    if value >= 100000:
        return f"{value / 1000:.1f}k×".replace(".", ",")
    return f"{value // 100},{value % 100:02d}×"


class PlinkoApp:
    def __init__(self, root: tk.Toplevel, casino):
        self.root, self.casino = root, casino
        saved = casino.load_game_state("plinko", {}) or {}
        self.stake_setting = str(saved.get("stake", "1,00"))
        try:
            parse_stake(self.stake_setting)
        except ValueError:
            self.stake_setting = "1,00"
        self.rows = int(saved.get("rows", 12)) if str(saved.get("rows", 12)).isdigit() else 12
        self.rows = min(16, max(8, self.rows))
        self.risk = saved.get("risk", "ŚREDNIE")
        if self.risk not in RISK_ALPHA:
            self.risk = "ŚREDNIE"
        self.turbo = bool(saved.get("turbo", False))
        self.sound_enabled = bool(saved.get("sound_enabled", True))
        raw_history = saved.get("history", [])
        self.history = raw_history[:12] if isinstance(raw_history, list) else []
        raw_stats = saved.get("stats", {}) if isinstance(saved.get("stats", {}), dict) else {}
        self.stats = {
            "drops": max(0, int(raw_stats.get("drops", 0))),
            "wins": max(0, int(raw_stats.get("wins", 0))),
            "staked": max(0, int(raw_stats.get("staked", 0))),
            "returned": max(0, int(raw_stats.get("returned", 0))),
            "best": max(0, int(raw_stats.get("best", 0))),
        }
        self.active_balls: list[dict] = []
        self.next_ball_id = 0
        self.animation_timer = None
        self.last_pocket = None
        self.toast_after = None

        screen_width, screen_height = root.winfo_screenwidth(), root.winfo_screenheight()
        self.window_width = min(1400, max(740, screen_width - 40))
        self.window_height = min(920, max(560, screen_height - 45))
        self.compact_layout = self.window_width < 1050
        root.title("Plinko · Silesian Casino")
        root.geometry(f"{self.window_width}x{self.window_height}")
        root.minsize(min(740, self.window_width), min(560, self.window_height))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close_app)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        self.build_ui()
        self.refresh_controls()
        self.draw_board()
        self.loading_splash = show_loading_screen(root, "plinko", duration_ms=1650,
                                                  on_complete=self._loading_done)

    @property
    def bankroll(self):
        return self.casino.bankroll

    def _money(self, cents: int) -> str:
        cents = int(cents)
        sign = "−" if cents < 0 else ""
        cents = abs(cents)
        return f"{sign}{cents // 100:,}".replace(",", " ") + f",{cents % 100:02d} zł"

    def _save_wallet(self):
        self.casino.save_bankroll()
        self.casino.refresh_wallet()
        if self.wallet_label.winfo_exists():
            self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")

    def _save_game(self):
        self.casino.save_game_state("plinko", {
            "stake": self.stake_setting, "rows": self.rows, "risk": self.risk,
            "turbo": self.turbo, "sound_enabled": self.sound_enabled,
            "history": self.history[:12], "stats": self.stats,
        })

    def build_ui(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=22, pady=(14, 8))
        tk.Button(top, text="‹ LOBBY", command=self.close_app, bg="#171f38", fg=WHITE,
                  activebackground=CYAN, activeforeground=BG, relief="flat",
                  font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2").pack(side="left", padx=(0, 13))
        title_box = tk.Frame(top, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text="◉  PLINKO", bg=BG, fg=WHITE,
                 font=("Segoe UI", 18, "bold")).pack(anchor="w")
        tk.Label(title_box, text="PIRAMIDA KOŁKÓW  ·  8–16 RZĘDÓW  ·  TRZY POZIOMY RYZYKA",
                 bg=BG, fg=CYAN, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.wallet_label = tk.Label(top, text="", bg=BG, fg=GOLD,
                                     font=("Segoe UI", 13, "bold"))
        self.wallet_label.pack(side="right", padx=(8, 0))
        tk.Button(top, text="⛶", command=self.toggle_fullscreen, bg="#171f38", fg=WHITE,
                  activebackground=CYAN, relief="flat", font=("Segoe UI Symbol", 12, "bold"),
                  padx=9, pady=5, cursor="hand2").pack(side="right", padx=7)

        viewport = tk.Frame(self.root, bg=BG)
        viewport.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.scroll_canvas = tk.Canvas(viewport, bg=BG, highlightthickness=0)
        self.scrollbar = tk.Scrollbar(viewport, orient="vertical", command=self.scroll_canvas.yview)
        self.scroll_canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scroll_canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.body = tk.Frame(self.scroll_canvas, bg=BG)
        self.body_window = self.scroll_canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _event: self.scroll_canvas.configure(scrollregion=self.scroll_canvas.bbox("all")))
        self.scroll_canvas.bind("<Configure>", self._resize_viewport)
        self.content = tk.Frame(self.body, bg=BG)
        self.content.pack(fill="x", padx=6, pady=(3, 10))
        self.board_panel = tk.Frame(self.content, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        self.controls_panel = tk.Frame(self.content, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        if self.compact_layout:
            self.board_panel.pack(fill="x", pady=(0, 10))
            self.controls_panel.pack(fill="x")
        else:
            self.board_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
            self.controls_panel.grid(row=0, column=1, sticky="nsew")
            self.content.grid_columnconfigure(0, weight=3, minsize=560)
            self.content.grid_columnconfigure(1, weight=2, minsize=300)
        self.build_board_panel()
        self.build_controls_panel()

        footer = tk.Frame(self.body, bg=BG)
        footer.pack(fill="x", padx=10, pady=(1, 13))
        tk.Label(footer, text="WYPŁATA = STAWKA × MNOŻNIK POLA  ·  WYNIKI LOSOWE, KAŻDY ZRZUT NIEZALEŻNY",
                 bg=BG, fg="#70809e", font=("Segoe UI", 8, "bold")).pack(anchor="w")

    def _resize_viewport(self, event):
        self.scroll_canvas.itemconfigure(self.body_window, width=event.width)
        new_compact = event.width < 1020
        if new_compact != self.compact_layout:
            if self.compact_layout:
                self.board_panel.pack_forget()
                self.controls_panel.pack_forget()
            else:
                self.board_panel.grid_forget()
                self.controls_panel.grid_forget()
            self.compact_layout = new_compact
            if new_compact:
                self.board_panel.pack(fill="x", pady=(0, 10))
                self.controls_panel.pack(fill="x")
            else:
                self.board_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
                self.controls_panel.grid(row=0, column=1, sticky="nsew")
                self.content.grid_columnconfigure(0, weight=3, minsize=560)
                self.content.grid_columnconfigure(1, weight=2, minsize=300)
        self.draw_board()

    def build_board_panel(self):
        head = tk.Frame(self.board_panel, bg=PANEL)
        head.pack(fill="x", padx=16, pady=(13, 1))
        tk.Label(head, text="PLANSZA ZRZUTU", bg=PANEL, fg=WHITE,
                 font=("Segoe UI", 11, "bold")).pack(side="left")
        self.board_info = tk.Label(head, text="", bg=PANEL, fg=SOFT,
                                   font=("Segoe UI", 9, "bold"))
        self.board_info.pack(side="right")
        self.board_canvas = tk.Canvas(self.board_panel, height=555, bg=PANEL_DARK,
                                      highlightthickness=0)
        self.board_canvas.pack(fill="both", expand=True, padx=10, pady=(8, 12))
        self.board_canvas.bind("<Configure>", lambda _event: self.draw_board())

    def build_controls_panel(self):
        pad = 17
        tk.Label(self.controls_panel, text="DROP CONTROL", bg=PANEL, fg=WHITE,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=pad, pady=(14, 10))
        tk.Label(self.controls_panel, text="STAWKA NA ZRZUT", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=pad)
        row = tk.Frame(self.controls_panel, bg=PANEL)
        row.pack(fill="x", padx=pad, pady=(5, 6))
        self.stake_var = tk.StringVar(value=self.stake_setting)
        self.stake_entry = tk.Entry(row, textvariable=self.stake_var, bg="#0a1020", fg=WHITE,
                                    insertbackground=WHITE, relief="flat", font=("Segoe UI", 14, "bold"),
                                    highlightthickness=1, highlightbackground=EDGE, highlightcolor=CYAN)
        self.stake_entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 6))
        tk.Label(row, text="zł", bg=PANEL, fg=SOFT, font=("Segoe UI", 10, "bold")).pack(side="right")
        chips = tk.Frame(self.controls_panel, bg=PANEL)
        chips.pack(fill="x", padx=pad, pady=(0, 13))
        for index, value in enumerate((50, 100, 500, 1000, 5000, 10000)):
            label = f"{value / 100:g}".replace(".", ",")
            tk.Button(chips, text=label, command=lambda cents=value: self.set_stake(cents),
                      bg="#1a2540", fg=WHITE, activebackground=CYAN, activeforeground=BG,
                      relief="flat", font=("Segoe UI", 8, "bold"), padx=8, pady=5,
                      cursor="hand2").grid(row=index // 3, column=index % 3, sticky="ew", padx=2, pady=2)
            chips.grid_columnconfigure(index % 3, weight=1)

        settings = tk.Frame(self.controls_panel, bg=PANEL)
        settings.pack(fill="x", padx=pad)
        tk.Label(settings, text="RZĘDY", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8, "bold")).grid(row=0, column=0, sticky="w")
        self.rows_var = tk.StringVar(value=str(self.rows))
        self.rows_combo = ttk.Combobox(settings, textvariable=self.rows_var,
                                       values=tuple(str(v) for v in range(8, 17)),
                                       state="readonly", width=7, font=("Segoe UI", 10, "bold"))
        self.rows_combo.grid(row=1, column=0, sticky="ew", pady=(4, 10))
        self.rows_combo.bind("<<ComboboxSelected>>", self.change_rows)
        tk.Label(settings, text="KIESZENIE", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8, "bold")).grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.pocket_count = tk.Label(settings, text=str(self.rows + 1), bg="#0a1020", fg=CYAN,
                                     font=("Segoe UI", 12, "bold"), padx=12, pady=6)
        self.pocket_count.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(4, 10))
        settings.grid_columnconfigure(0, weight=1)
        settings.grid_columnconfigure(1, weight=1)

        tk.Label(self.controls_panel, text="POZIOM RYZYKA", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=pad, pady=(1, 5))
        risk_row = tk.Frame(self.controls_panel, bg=PANEL)
        risk_row.pack(fill="x", padx=pad)
        self.risk_buttons = {}
        for risk, label in (("NISKIE", "NISKIE"), ("ŚREDNIE", "ŚREDNIE"), ("WYSOKIE", "WYSOKIE")):
            button = tk.Button(risk_row, text=label, command=lambda value=risk: self.change_risk(value),
                               bg="#1a2540", fg=WHITE, activebackground=CYAN, relief="flat",
                               font=("Segoe UI", 8, "bold"), padx=8, pady=7, cursor="hand2")
            button.pack(side="left", fill="x", expand=True, padx=2)
            self.risk_buttons[risk] = button

        self.drop_button = tk.Button(self.controls_panel, text="ZRZUĆ KULKĘ", command=self.drop_ball,
                                     bg="#45d7c3", fg="#07131c", activebackground="#8ff3df",
                                     activeforeground="#07131c", relief="flat",
                                     font=("Segoe UI", 14, "bold"), padx=12, pady=12,
                                     cursor="hand2")
        self.drop_button.pack(fill="x", padx=pad, pady=(15, 7))
        self.status_label = tk.Label(self.controls_panel, text="Gotowa do gry · wybierz ustawienia i stawkę.",
                                     bg=PANEL, fg=SOFT, font=("Segoe UI", 9, "bold"),
                                     wraplength=300, justify="left")
        self.status_label.pack(fill="x", padx=pad, pady=(0, 8))

        options = tk.Frame(self.controls_panel, bg=PANEL)
        options.pack(fill="x", padx=pad, pady=(0, 11))
        self.turbo_var = tk.BooleanVar(value=self.turbo)
        self.sound_var = tk.BooleanVar(value=self.sound_enabled)
        tk.Checkbutton(options, text="Turbo", variable=self.turbo_var, command=self.toggle_turbo,
                       bg=PANEL, fg=SOFT, selectcolor="#0a1020", activebackground=PANEL,
                       activeforeground=WHITE, font=("Segoe UI", 9)).pack(side="left")
        tk.Checkbutton(options, text="Dźwięk", variable=self.sound_var, command=self.toggle_sound,
                       bg=PANEL, fg=SOFT, selectcolor="#0a1020", activebackground=PANEL,
                       activeforeground=WHITE, font=("Segoe UI", 9)).pack(side="right")

        stats = tk.Frame(self.controls_panel, bg="#0d1426", highlightbackground=EDGE, highlightthickness=1)
        stats.pack(fill="x", padx=pad, pady=(0, 10))
        tk.Label(stats, text="STATYSTYKI SESJI", bg="#0d1426", fg=CYAN,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 4))
        self.stats_label = tk.Label(stats, text="", bg="#0d1426", fg=SOFT,
                                    font=("Segoe UI", 8), justify="left")
        self.stats_label.pack(anchor="w", padx=10, pady=(0, 9))
        tk.Label(self.controls_panel, text="OSTATNIE ZRZUTY", bg=PANEL, fg=WHITE,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=pad, pady=(3, 4))
        self.history_label = tk.Label(self.controls_panel, text="Jeszcze brak wyników.", bg=PANEL,
                                      fg=SOFT, font=("Segoe UI", 8), justify="left", anchor="w")
        self.history_label.pack(fill="x", padx=pad, pady=(0, 13))

    def _loading_done(self):
        self.refresh_controls()

    def set_stake(self, cents: int):
        self.stake_setting = f"{cents // 100},{cents % 100:02d}"
        self.stake_var.set(self.stake_setting)
        self._save_game()

    def change_rows(self, _event=None):
        if self.active_balls:
            return
        self.rows = min(16, max(8, int(self.rows_var.get())))
        self.last_pocket = None
        self._save_game()
        self.draw_board()
        self.refresh_controls()

    def change_risk(self, risk: str):
        if self.active_balls:
            return
        self.risk = risk
        self.last_pocket = None
        self._save_game()
        self.draw_board()
        self.refresh_controls()

    def toggle_turbo(self):
        self.turbo = self.turbo_var.get()
        self._save_game()

    def toggle_sound(self):
        self.sound_enabled = self.sound_var.get()
        self._save_game()

    def refresh_controls(self):
        if not hasattr(self, "drop_button"):
            return
        self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")
        self.pocket_count.config(text=str(self.rows + 1))
        for risk, button in self.risk_buttons.items():
            button.configure(bg=CYAN if risk == self.risk else "#1a2540",
                             fg=BG if risk == self.risk else WHITE)
        ball_count = len(self.active_balls)
        self.drop_button.configure(
            state="disabled" if ball_count >= MAX_ACTIVE_BALLS else "normal",
            text=f"ZRZUĆ KULKĘ  ·  {ball_count}/{MAX_ACTIVE_BALLS} W LOCIE" if ball_count else "ZRZUĆ KULKĘ",
        )
        self.rows_combo.configure(state="disabled" if ball_count else "readonly")
        for button in self.risk_buttons.values():
            button.configure(state="disabled" if ball_count else "normal")
        roi = "—" if self.stats["staked"] == 0 else f"{self.stats['returned'] / self.stats['staked'] * 100:.1f}%".replace(".", ",")
        self.stats_label.configure(text=(
            f"Zrzuty: {self.stats['drops']}   ·   Trafione wygrane: {self.stats['wins']}\n"
            f"Postawiono: {self._money(self.stats['staked'])}   ·   Zwrot: {self._money(self.stats['returned'])}\n"
            f"RTP sesji: {roi}   ·   Rekord: {fmt_multiplier(self.stats['best']) if self.stats['best'] else '—'}"
        ))
        if self.history:
            lines = []
            for item in self.history[:8]:
                try:
                    mult, net, pocket, rows = (int(item[key]) for key in ("multiplier", "net", "pocket", "rows"))
                    marker = "+" if net > 0 else "−" if net < 0 else "±"
                    lines.append(f"{marker}  kieszeń {pocket + 1}/{rows + 1}   {fmt_multiplier(mult)}   {self._money(abs(net))}")
                except (KeyError, TypeError, ValueError):
                    continue
            history_text = "\n".join(lines) or "Jeszcze brak wyników."
        else:
            history_text = "Jeszcze brak wyników."
        self.history_label.configure(text=history_text)

    def _geometry(self):
        width = max(560, self.board_canvas.winfo_width())
        height = max(440, self.board_canvas.winfo_height())
        margin = 44
        center = width / 2
        top, bottom = 40, height - 79
        spacing = (width - 2 * margin) / self.rows
        vertical = (bottom - top) / self.rows
        return width, height, margin, center, top, bottom, spacing, vertical

    def draw_board(self):
        if not hasattr(self, "board_canvas") or not self.board_canvas.winfo_exists():
            return
        canvas = self.board_canvas
        canvas.delete("all")
        width, height, margin, center, top, bottom, spacing, vertical = self._geometry()
        for index in range(8):
            y = top + index * (height - top - 48) / 8
            canvas.create_line(0, y, width, y, fill="#111c31", width=1)
        canvas.create_oval(center - 75, top - 20, center + 75, top + 36,
                           fill="#17243c", outline="#294066", width=2)
        canvas.create_text(center, top + 8, text="DROP", fill=CYAN,
                           font=("Segoe UI", 9, "bold"))

        multipliers = multipliers_for(self.rows, self.risk)
        probabilities = landing_probabilities(self.rows)
        for level in range(self.rows):
            y = top + level * vertical
            for column in range(level + 1):
                x = center + (2 * column - level) * spacing / 2
                radius = max(3, min(5, spacing * .095))
                canvas.create_oval(x - radius - 4, y - radius - 4, x + radius + 4, y + radius + 4,
                                   fill="#10243a", outline="")
                canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                   fill="#a6c8dc", outline=CYAN, width=1)
        for ball in self.active_balls:
            if ball.get("position") is None:
                continue
            x, y = ball["position"]
            canvas.create_oval(x - 11, y - 11, x + 11, y + 11,
                               fill="#f7fffe", outline=CYAN, width=2)
            canvas.create_oval(x - 5, y - 7, x - 1, y - 3, fill="white", outline="")

        slot_top, slot_bottom = bottom + 7, height - 14
        slot_width = (width - 2 * margin) / (self.rows + 1)
        for pocket, multiplier in enumerate(multipliers):
            x1 = margin + pocket * slot_width + 1
            x2 = margin + (pocket + 1) * slot_width - 1
            selected = pocket == self.last_pocket
            probability_percent = float(probabilities[pocket]) * 100
            color = CYAN if selected else self._multiplier_color(multiplier)
            canvas.create_rectangle(x1, slot_top, x2, slot_bottom,
                                    fill="#16334a" if selected else "#141f35",
                                    outline=color, width=2 if selected else 1)
            font_size = 8 if self.rows >= 14 else 9
            canvas.create_text((x1 + x2) / 2, slot_top + 15,
                               text=fmt_multiplier(multiplier), fill=color,
                               font=("Segoe UI", font_size, "bold"))
            canvas.create_text((x1 + x2) / 2, slot_top + 33,
                               text=f"{probability_percent:.1f}%".replace(".", ","),
                               fill=SOFT, font=("Segoe UI", 7))
        active = len(self.active_balls)
        active_text = f"  ·  W LOCIE {active}/{MAX_ACTIVE_BALLS}" if active else ""
        self.board_info.configure(text=f"{self.rows} RZĘDÓW  ·  {self.rows + 1} KIESZENI  ·  {self.risk}{active_text}")

    @staticmethod
    def _multiplier_color(multiplier: int) -> str:
        if multiplier >= 1000:
            return "#ffbd73"
        if multiplier >= 200:
            return "#e89bff"
        if multiplier >= 100:
            return "#8edeb4"
        return "#88a4c4"

    def drop_ball(self):
        if len(self.active_balls) >= MAX_ACTIVE_BALLS:
            self.status_label.configure(text=f"Limit {MAX_ACTIVE_BALLS} kulek w locie. Poczekaj na lądowanie pierwszej.", fg=RED)
            return
        try:
            stake = parse_stake(self.stake_var.get())
        except ValueError as error:
            self.status_label.configure(text=str(error), fg=RED)
            return
        if stake > int(round(self.bankroll * 100)):
            self.status_label.configure(text="Saldo jest za małe na tę stawkę.", fg=RED)
            return
        self.stake_setting = self.stake_var.get().strip()
        self.rows = int(self.rows_var.get())
        path = [random.SystemRandom().getrandbits(1) for _ in range(self.rows)]
        pocket = sum(path)
        multiplier = multipliers_for(self.rows, self.risk)[pocket]
        gross = payout_cents(stake, multiplier)
        ball = {
            "id": self.next_ball_id, "stake": stake, "pocket": pocket,
            "multiplier": multiplier, "gross": gross, "rows": self.rows,
            "risk": self.risk, "path": path, "started_at": time.perf_counter(),
            "position": None,
        }
        self.next_ball_id += 1
        self.active_balls.append(ball)
        self.stats["drops"] += 1
        self.stats["staked"] += stake
        self.casino.bankroll = round(self.bankroll - stake / 100, 2)
        self._save_wallet()
        self._save_game()
        if self.sound_enabled:
            play_effect("chip")
        self.refresh_controls()
        if self.turbo:
            self.active_balls.remove(ball)
            self._settle_balls([ball])
        else:
            self.status_label.configure(text=f"W locie: {len(self.active_balls)}/{MAX_ACTIVE_BALLS} kulek · możesz puszczać kolejne.", fg=CYAN)
            self._schedule_animation()

    def _point(self, decisions: int, rights: int):
        _w, _h, _m, center, top, _bottom, spacing, vertical = self._geometry()
        return center + (2 * rights - decisions) * spacing / 2, top + decisions * vertical

    def _schedule_animation(self):
        if self.active_balls and self.animation_timer is None:
            self.animation_timer = self.root.after(ANIMATION_TICK_MS, self._animate_tick)

    def _animate_tick(self):
        self.animation_timer = None
        if not self.active_balls:
            return
        now = time.perf_counter()
        remaining = []
        completed = []
        for ball in self.active_balls:
            elapsed_ms = (now - ball["started_at"]) * 1000
            duration_ms = ball["rows"] * STEP_DURATION_MS
            if elapsed_ms >= duration_ms:
                completed.append(ball)
                continue
            step = min(ball["rows"] - 1, int(elapsed_ms // STEP_DURATION_MS))
            fraction = (elapsed_ms - step * STEP_DURATION_MS) / STEP_DURATION_MS
            smooth = fraction * fraction * (3 - 2 * fraction)
            previous_rights = sum(ball["path"][:step])
            next_rights = previous_rights + ball["path"][step]
            start_x, start_y = self._point(step, previous_rights)
            end_x, end_y = self._point(step + 1, next_rights)
            ball["position"] = (start_x + (end_x - start_x) * smooth,
                                start_y + (end_y - start_y) * smooth)
            remaining.append(ball)
        self.active_balls = remaining
        self.draw_board()
        if completed:
            self._settle_balls(completed)
        if self.active_balls:
            self._schedule_animation()

    def _settle_balls(self, balls: list[dict]):
        if not balls:
            return
        total_gross = sum(ball["gross"] for ball in balls)
        self.casino.bankroll = round(self.bankroll + total_gross / 100, 2)
        self.stats["returned"] += total_gross
        had_win = False
        for ball in balls:
            net = ball["gross"] - ball["stake"]
            if net > 0:
                self.stats["wins"] += 1
                had_win = True
            self.stats["best"] = max(self.stats["best"], ball["multiplier"])
            self.history.insert(0, {"multiplier": ball["multiplier"], "net": net,
                                    "pocket": ball["pocket"], "rows": ball["rows"]})
        self.history = self.history[:12]
        latest = balls[-1]
        self.last_pocket = latest["pocket"]
        if had_win and self.sound_enabled:
            play_effect("win")
        self._save_wallet()
        self._save_game()
        self.draw_board()
        self.refresh_controls()
        net = latest["gross"] - latest["stake"]
        if net > 0:
            text = f"WYGRANA  +{self._money(net)}  ·  wypłata {self._money(latest['gross'])}"
            color = GREEN
        elif net == 0:
            text = f"ZWROT STAWKI  ·  {self._money(latest['gross'])}"
            color = CYAN
        else:
            text = f"KIESZEŃ {latest['pocket'] + 1}  ·  {fmt_multiplier(latest['multiplier'])}  ·  {self._money(net)}"
            color = SOFT
        if len(balls) > 1:
            text = f"{len(balls)} KULEK WYLĄDOWAŁO  ·  {text}"
        self.status_label.configure(text=text, fg=color)
        if self.toast_after:
            try:
                self.root.after_cancel(self.toast_after)
            except tk.TclError:
                pass
        self.toast_after = self.root.after(4200, lambda: self.status_label.configure(fg=SOFT))

    def toggle_fullscreen(self, _event=None):
        self.fullscreen = not getattr(self, "fullscreen", False)
        self.root.attributes("-fullscreen", self.fullscreen)

    def exit_fullscreen(self, _event=None):
        if getattr(self, "fullscreen", False):
            self.fullscreen = False
            self.root.attributes("-fullscreen", False)

    def close_app(self):
        if self.animation_timer is not None:
            try:
                self.root.after_cancel(self.animation_timer)
            except tk.TclError:
                pass
            self.animation_timer = None
        if self.active_balls:
            balls, self.active_balls = self.active_balls, []
            self._settle_balls(balls)
        self._save_game()
        self.root.destroy()
        self.casino.return_to_lobby()
