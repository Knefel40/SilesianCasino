"""Local Crash game for the Silesian Casino desktop app."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from fractions import Fraction
import math
import random
import time
import tkinter as tk
from tkinter import messagebox, ttk

from blackjack import BG, GOLD, MUTED, WHITE, format_amount
from audio_effects import play_effect
from loading_screen import show_loading_screen


PANEL = "#11182b"
PANEL_DARK = "#0b1120"
EDGE = "#293653"
CYAN = "#56e6d3"
BLUE = "#6aa8ff"
SOFT = "#a9b6d2"
RED = "#fb6678"
GREEN = "#71e6b2"
RTP = Fraction(97, 100)
BET_PRESETS = (10, 20, 50, 100, 200, 500, 1000, 2500, 5000, 10000)


def parse_bet(text: str) -> int:
    try:
        value = Decimal(str(text).strip().replace(" ", "").replace(",", "."))
    except InvalidOperation as error:
        raise ValueError("Podaj prawidłową stawkę w złotych.") from error
    if not value.is_finite() or value <= 0:
        raise ValueError("Stawka musi być dodatnią, skończoną kwotą.")
    cents = value*100
    if cents != cents.to_integral_value():
        raise ValueError("Stawka może mieć najwyżej dwa miejsca po przecinku.")
    return int(cents)


def parse_target(text: str) -> int:
    try:
        value = Decimal(str(text).strip().replace(" ", "").replace(",", "."))
    except InvalidOperation as error:
        raise ValueError("Podaj prawidłowy mnożnik auto cash-out.") from error
    if not value.is_finite() or value < Decimal("1.01") or value > Decimal("10000"):
        raise ValueError("Auto cash-out musi być od 1,01× do 10 000,00×.")
    cents = value*100
    if cents != cents.to_integral_value():
        raise ValueError("Mnożnik może mieć najwyżej dwa miejsca po przecinku.")
    return int(cents)


def draw_crash_point(rng=None) -> int:
    """Return a pre-generated crash multiplier in hundredths, with 97% RTP."""
    source = rng or random.SystemRandom()
    roll = source.random()
    if roll >= 1:
        roll = math.nextafter(1.0, 0.0)
    value = float(RTP)/(1.0-roll)
    return max(100, int(math.ceil(value*100)))


def multiplier_at(elapsed: float) -> int:
    """Smoothly growing exponential multiplier, rounded down to 0.01x."""
    return max(100, int(math.floor(math.exp(max(0.0, elapsed)/5.5)*100)))


def payout_cents(stake_cents: int, multiplier_cents: int) -> int:
    amount = Fraction(stake_cents*multiplier_cents, 100)
    return (2*amount.numerator+amount.denominator)//(2*amount.denominator)


def fmt_multiplier(value: int) -> str:
    return f"{value//100},{value%100:02d}×"


class CrashApp:
    def __init__(self, root: tk.Toplevel, casino):
        self.root, self.casino = root, casino
        saved = casino.load_game_state("crash", {}) or {}
        self.bet_setting = str(saved.get("bet", "5,00"))
        try:
            if parse_bet(self.bet_setting) <= 0:
                self.bet_setting = "5,00"
        except ValueError:
            self.bet_setting = "5,00"
        self.auto_enabled = bool(saved.get("auto_enabled", False))
        self.auto_setting = str(saved.get("auto_target", "2,00"))
        try:
            parse_target(self.auto_setting)
        except ValueError:
            self.auto_setting = "2,00"
        self.sound_enabled = bool(saved.get("sound_enabled", True))
        self.turbo = bool(saved.get("turbo_enabled", False))
        history = saved.get("history", [])
        self.history = [int(value) for value in history if isinstance(value, int) and value >= 100][:15] if isinstance(history, list) else []
        raw_stats = saved.get("stats", {}) if isinstance(saved.get("stats", {}), dict) else {}
        self.stats = {
            "rounds": max(0, int(raw_stats.get("rounds", 0))),
            "busts": max(0, int(raw_stats.get("busts", 0))),
            "cashouts": max(0, int(raw_stats.get("cashouts", 0))),
            "staked": max(0, int(raw_stats.get("staked", 0))),
            "returned": max(0, int(raw_stats.get("returned", 0))),
            "best": max(100, int(raw_stats.get("best", 100))),
        }

        self.phase = "loading"
        self.round_bet = 0
        self.player_has_bet = False
        self.player_cashed = False
        self.cashout_multiplier = 100
        self.crash_point = None
        self.current_multiplier = 100
        self.round_start = 0.0
        self.sim_elapsed = 0.0
        self.last_tick_time = 0.0
        self.countdown = 3
        self.timer_id = None
        self.fullscreen = False
        self.last_profit = 0
        self.bet_buttons = []
        self.history_labels = []
        self.toast = None

        screen_width, screen_height = root.winfo_screenwidth(), root.winfo_screenheight()
        self.window_width = min(1360, max(720, screen_width-40))
        self.window_height = min(900, max(600, screen_height-50))
        self.compact_layout = self.window_width < 1050
        root.title("Crash · Silesian Casino")
        root.geometry(f"{self.window_width}x{self.window_height}")
        root.minsize(min(820, self.window_width), min(560, self.window_height))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close_app)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        self.build_ui()
        self.refresh_controls()
        self.render_graph()
        self.loading_splash = show_loading_screen(root, "crash", duration_ms=1850,
                                                  on_complete=self._begin_betting)

    @property
    def bankroll(self):
        return self.casino.bankroll

    def _money(self, cents: int) -> str:
        cents = int(cents)
        sign = "−" if cents < 0 else ""
        cents = abs(cents)
        return f"{sign}{cents//100:,}".replace(",", " ")+f",{cents%100:02d} zł"

    def _save_wallet(self):
        self.casino.save_bankroll()
        self.casino.refresh_wallet()
        if self.wallet_label.winfo_exists():
            self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")

    def _save_game(self):
        self.casino.save_game_state("crash", {
            "bet": self.bet_setting,
            "auto_enabled": self.auto_enabled,
            "auto_target": self.auto_setting,
            "sound_enabled": self.sound_enabled,
            "turbo_enabled": self.turbo,
            "history": self.history[:15],
            "stats": self.stats,
        })

    def build_ui(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=22, pady=(14, 8))
        tk.Button(top, text="‹ LOBBY", command=self.close_app, bg="#171f38", fg=WHITE,
                  activebackground=CYAN, activeforeground=BG, relief="flat",
                  font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2").pack(side="left", padx=(0, 13))
        title_box = tk.Frame(top, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text="↗  CRASH", bg=BG, fg=WHITE,
                 font=("Segoe UI", 19, "bold")).pack(anchor="w")
        tk.Label(title_box, text="WZROST • MOMENT WYJŚCIA • EMOCJE", bg=BG, fg=BLUE,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.wallet_label = tk.Label(top, text="", bg=BG, fg=GOLD,
                                     font=("Segoe UI", 13, "bold"))
        self.wallet_label.pack(side="right", padx=(8, 0))
        tk.Button(top, text="⛶", command=self.toggle_fullscreen, bg="#171f38", fg=WHITE,
                  activebackground=CYAN, relief="flat", font=("Segoe UI Symbol", 12, "bold"),
                  padx=9, pady=5, cursor="hand2").pack(side="right", padx=7)

        viewport = tk.Frame(self.root, bg=BG)
        viewport.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.canvas = tk.Canvas(viewport, bg=BG, highlightthickness=0)
        self.scrollbar = tk.Scrollbar(viewport, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.body = tk.Frame(self.canvas, bg=BG)
        self.body_window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._resize_viewport)

        self.top_spacer = tk.Frame(self.body, bg=BG, height=0)
        self.top_spacer.pack(fill="both", expand=True)
        self.content = tk.Frame(self.body, bg=BG)
        self.content.pack(fill="x", padx=8, pady=(8, 12))
        self.chart_panel = tk.Frame(self.content, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        self.control_panel = tk.Frame(self.content, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        if self.compact_layout:
            self.chart_panel.pack(fill="x", pady=(0, 10))
            self.control_panel.pack(fill="x")
        else:
            self.chart_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
            self.control_panel.grid(row=0, column=1, sticky="nsew")
            self.content.grid_columnconfigure(0, weight=3, minsize=520)
            self.content.grid_columnconfigure(1, weight=2, minsize=330)
            self.content.grid_rowconfigure(0, weight=1)
        self.build_chart()
        self.build_controls()
        self.bottom_spacer = tk.Frame(self.body, bg=BG, height=0)
        self.bottom_spacer.pack(fill="both", expand=True)

    def build_chart(self):
        top = tk.Frame(self.chart_panel, bg=PANEL)
        top.pack(fill="x", padx=19, pady=(15, 3))
        tk.Label(top, text="WYKRES LOTU", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.phase_badge = tk.Label(top, text="GOTOWY", bg="#132438", fg=SOFT,
                                    font=("Segoe UI", 8, "bold"), padx=9, pady=4)
        self.phase_badge.pack(side="right")
        self.graph = tk.Canvas(self.chart_panel, bg="#091321", highlightthickness=0, height=420)
        self.graph.pack(fill="both", expand=True, padx=13, pady=(4, 8))
        self.graph.bind("<Configure>", lambda _event: self.render_graph())
        self.big_multiplier = tk.Label(self.graph, text="1,00×", bg="#091321", fg=WHITE,
                                       font=("Segoe UI", 34, "bold"))
        self.big_multiplier.place(relx=.5, rely=.39, anchor="center")
        self.graph_caption = tk.Label(self.graph, text="Wybierz stawkę i rozpocznij rundę",
                                      bg="#091321", fg=SOFT, font=("Segoe UI", 10, "bold"))
        self.graph_caption.place(relx=.5, rely=.52, anchor="center")

        history_box = tk.Frame(self.chart_panel, bg="#0c1424")
        history_box.pack(fill="x", padx=13, pady=(0, 13))
        tk.Label(history_box, text="OSTATNIE CRASHE", bg="#0c1424", fg=SOFT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=12, pady=(8, 4))
        self.history_strip = tk.Frame(history_box, bg="#0c1424")
        self.history_strip.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(history_box, text="Rundy losowane niezależnie  ·  RTP lokalnej wersji 97%",
                 bg="#0c1424", fg="#71819d", font=("Segoe UI", 7)).pack(anchor="w", padx=12, pady=(0, 8))
        self._refresh_history()

    def build_controls(self):
        pad = 17
        tk.Label(self.control_panel, text="TWOJA RUNDA", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=pad, pady=(15, 8))
        self.bet_var = tk.StringVar(value=self.bet_setting)
        tk.Label(self.control_panel, text="WYBIERZ STAWKĘ", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=pad, pady=(0, 4))
        bet_grid = tk.Frame(self.control_panel, bg=PANEL)
        bet_grid.pack(fill="x", padx=pad)
        for index, amount in enumerate(BET_PRESETS):
            label = self._money(amount).replace(" zł", "")
            button = tk.Button(bet_grid, text=label, command=lambda value=amount: self.select_bet(value),
                               bg="#1a2540", fg=WHITE, activebackground="#263b5d",
                               relief="flat", font=("Segoe UI", 8, "bold"), padx=6, pady=5,
                               cursor="hand2")
            button.grid(row=index//5, column=index%5, sticky="ew", padx=2, pady=2)
            bet_grid.grid_columnconfigure(index%5, weight=1)
            self.bet_buttons.append((amount, button))
        custom_row = tk.Frame(self.control_panel, bg=PANEL)
        custom_row.pack(fill="x", padx=pad, pady=(5, 10))
        self.bet_entry = ttk.Entry(custom_row, textvariable=self.bet_var, width=11, font=("Segoe UI", 10))
        self.bet_entry.pack(side="left", ipady=3)
        tk.Label(custom_row, text="zł", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=6)
        tk.Button(custom_row, text="MAX", command=self.select_max_bet, bg="#23334e", fg=CYAN,
                  activebackground="#304969", relief="flat", font=("Segoe UI", 8, "bold"),
                  padx=10, pady=6, cursor="hand2").pack(side="right")
        self.bet_var.trace_add("write", lambda *_args: self.refresh_controls())

        self.auto_var = tk.BooleanVar(value=self.auto_enabled)
        auto_row = tk.Frame(self.control_panel, bg=PANEL)
        auto_row.pack(fill="x", padx=pad, pady=(2, 5))
        self.auto_check = tk.Checkbutton(auto_row, text="Auto cash-out przy", variable=self.auto_var,
                                         command=self._auto_changed, bg=PANEL, fg=WHITE,
                                         activebackground=PANEL, activeforeground=WHITE,
                                         selectcolor="#202d4d", font=("Segoe UI", 9))
        self.auto_check.pack(side="left")
        self.auto_var_entry = tk.StringVar(value=self.auto_setting)
        self.auto_entry = ttk.Entry(auto_row, textvariable=self.auto_var_entry, width=7,
                                    font=("Segoe UI", 9))
        self.auto_entry.pack(side="left", padx=(4, 3))
        tk.Label(auto_row, text="×", bg=PANEL, fg=SOFT, font=("Segoe UI", 9, "bold")).pack(side="left")

        self.sound_var = tk.BooleanVar(value=self.sound_enabled)
        self.sound_check = tk.Checkbutton(self.control_panel, text="Efekty dźwiękowe", variable=self.sound_var,
                                          command=self._sound_changed, bg=PANEL, fg=SOFT,
                                          activebackground=PANEL, activeforeground=WHITE,
                                          selectcolor="#202d4d", font=("Segoe UI", 8))
        self.sound_check.pack(anchor="w", padx=pad, pady=(0, 5))

        self.turbo_button = tk.Button(self.control_panel, text="⚡ TURBO ×6  ·  WYŁĄCZONE",
                                      command=self.toggle_turbo, bg="#182b3c", fg=BLUE,
                                      activebackground="#234357", relief="flat",
                                      font=("Segoe UI", 8, "bold"), padx=10, pady=7, cursor="hand2")
        self.turbo_button.pack(fill="x", padx=pad, pady=(0, 5))

        self.payout_label = tk.Label(self.control_panel, text="Potencjalna wypłata: —", bg="#0b1120",
                                     fg=WHITE, font=("Segoe UI", 10, "bold"), padx=10, pady=8)
        self.payout_label.pack(fill="x", padx=pad, pady=(4, 3))
        self.status_label = tk.Label(self.control_panel, text="Stawiasz przed startem. Wypłać, zanim wykres pęknie.",
                                     bg=PANEL, fg=SOFT, wraplength=300, justify="left",
                                     font=("Segoe UI", 9, "bold"))
        self.status_label.pack(fill="x", padx=pad, pady=(1, 8))
        self.start_button = tk.Button(self.control_panel, text="POSTAW", command=self.place_bet,
                                      bg=GOLD, fg=BG, activebackground="#f3d982", relief="flat",
                                      font=("Segoe UI", 11, "bold"), padx=12, pady=10, cursor="hand2")
        self.start_button.pack(fill="x", padx=pad, pady=(2, 5))
        self.cashout_button = tk.Button(self.control_panel, text="CASH OUT  ·  1,00×", command=self.cash_out,
                                        bg="#145448", fg=WHITE, activebackground=CYAN,
                                        activeforeground=BG, relief="flat", font=("Segoe UI", 11, "bold"),
                                        padx=10, pady=10, cursor="hand2", state="disabled")
        self.cashout_button.pack(fill="x", padx=pad, pady=(0, 5))
        self.cancel_button = tk.Button(self.control_panel, text="ANULUJ ZAKŁAD", command=self.cancel_bet,
                                       bg="#24304a", fg=SOFT, activebackground="#344361", relief="flat",
                                       font=("Segoe UI", 8, "bold"), padx=10, pady=6,
                                       cursor="hand2", state="disabled")
        self.cancel_button.pack(fill="x", padx=pad, pady=(0, 7))
        self.stats_label = tk.Label(self.control_panel, text="", bg="#0b1120", fg=SOFT,
                                    justify="left", font=("Segoe UI", 8), padx=10, pady=7)
        self.stats_label.pack(fill="x", padx=pad, pady=(3, 13))

    def _resize_viewport(self, event):
        self.canvas.itemconfigure(self.body_window, width=event.width,
                                  height=max(event.height, self.body.winfo_reqheight()))
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.render_graph()

    def select_bet(self, cents: int):
        self.bet_var.set(f"{cents//100},{cents%100:02d}")

    def select_max_bet(self):
        cents = max(0, round(self.bankroll*100))
        if cents:
            self.select_bet(cents)

    def _auto_changed(self):
        self.auto_enabled = bool(self.auto_var.get())
        self.auto_setting = self.auto_var_entry.get()
        self._save_game()
        self.refresh_controls()

    def _sound_changed(self):
        self.sound_enabled = bool(self.sound_var.get())
        self._save_game()

    def refresh_controls(self):
        if not hasattr(self, "start_button"):
            return
        can_edit = self.phase == "betting" and not self.player_has_bet
        for control in (self.bet_entry, self.auto_check, self.auto_entry, self.sound_check):
            control.configure(state="normal" if can_edit else "disabled")
        for amount, button in self.bet_buttons:
            button.configure(state="normal" if can_edit else "disabled",
                             bg=GOLD if self.bet_var.get().strip().replace(",", ".") == f"{amount/100:.2f}" else "#1a2540",
                             fg=BG if self.bet_var.get().strip().replace(",", ".") == f"{amount/100:.2f}" else WHITE)
        if self.phase == "betting":
            try:
                bet_text = self._money(parse_bet(self.bet_var.get()))
            except ValueError:
                bet_text = "WYBIERZ STAWKĘ"
            start_text = (f"ZAKŁAD POSTAWIONY  ·  START ZA {self.countdown}s" if self.player_has_bet
                          else f"POSTAW  {bet_text}  ·  START ZA {self.countdown}s")
        elif self.phase == "running":
            start_text = "LOT W TOKU  ·  OBSERWUJ WYKRES"
        elif self.phase == "finished":
            start_text = "KOLEJNA RUNDA ZA CHWILĘ"
        else:
            start_text = "ŁADOWANIE CRASH…"
        can_place = self.phase == "betting" and not self.player_has_bet
        self.start_button.configure(state="normal" if can_place else "disabled", text=start_text)
        can_cash = (self.phase == "running" and self.player_has_bet and
                    not self.player_cashed and self.current_multiplier >= 101)
        self.cashout_button.configure(state="normal" if can_cash else "disabled")
        can_cancel = self.phase == "betting" and self.player_has_bet
        self.cancel_button.configure(
            state="normal" if can_cancel else "disabled",
            text=f"ANULUJ ZAKŁAD  ·  {self.countdown}s" if can_cancel else "ANULUJ ZAKŁAD",
        )
        self.turbo_button.configure(text="⚡ TURBO ×6  ·  WŁĄCZONE" if self.turbo else "⚡ TURBO ×6  ·  WYŁĄCZONE",
                                    fg=CYAN if self.turbo else BLUE)
        self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")
        if self.phase == "betting":
            try:
                bet = parse_bet(self.bet_var.get())
                self.payout_label.config(text=(f"Zakład w grze: {self._money(self.round_bet)}" if self.player_has_bet
                                               else f"Stawka: {self._money(bet)}  ·  przy 2,00×: {self._money(payout_cents(bet, 200))}"))
            except ValueError:
                self.payout_label.config(text="Wpisz prawidłową stawkę.")
        elif self.phase == "running" and not self.player_has_bet:
            self.payout_label.config(text="Bez zakładu · obserwujesz punkt crasha.")
        self._refresh_stats()

    def _begin_betting(self):
        if not self.root.winfo_exists():
            return
        self.timer_id = None
        self.phase = "betting"
        self.countdown = 5
        self.round_bet = 0
        self.player_has_bet = False
        self.player_cashed = False
        self.cashout_multiplier = 100
        self.crash_point = None
        self.current_multiplier = 100
        self.sim_elapsed = 0.0
        self.big_multiplier.config(text="1,00×", fg=WHITE)
        self.phase_badge.config(text="ZAKŁADY OTWARTE", fg=CYAN)
        self.graph_caption.config(text="POSTAW ZAKŁAD  ·  START ZA 5s", fg=CYAN)
        self.status_label.config(text="Postaw zakład przed startem albo obserwuj rundę bez stawki.", fg=WHITE)
        self.refresh_controls()
        self.render_graph()
        self.timer_id = self.root.after(1000, self._betting_tick)

    def place_bet(self):
        if self.phase != "betting" or self.player_has_bet:
            return
        try:
            bet = parse_bet(self.bet_var.get())
            if self.auto_var.get():
                parse_target(self.auto_var_entry.get())
            if bet > round(self.bankroll*100):
                raise ValueError("Nie masz wystarczającego salda na tę stawkę.")
        except ValueError as error:
            messagebox.showerror("Nieprawidłowa stawka", str(error), parent=self.root)
            return
        self.bet_setting = self.bet_var.get()
        self.auto_enabled = bool(self.auto_var.get())
        self.auto_setting = self.auto_var_entry.get()
        self.round_bet = bet
        self.player_has_bet = True
        self.player_cashed = False
        self.casino.bankroll = round(self.bankroll-bet/100, 2)
        self.stats["staked"] += bet
        self._save_game()
        self._save_wallet()
        self.status_label.config(text=f"Zakład {self._money(bet)} przyjęty · start za {self.countdown}s. Możesz jeszcze anulować.", fg=WHITE)
        self.graph_caption.config(text=f"ZAKŁAD PRZYJĘTY  ·  START ZA {self.countdown}s", fg=BLUE)
        self.phase_badge.config(text="ZAKŁAD PRZYJĘTY", fg=BLUE)
        if self.sound_enabled:
            play_effect("chip")
        self.refresh_controls()
        self.render_graph()
        

    def _betting_tick(self):
        if self.phase != "betting":
            return
        self.timer_id = None
        self.countdown -= 1
        if self.countdown > 0:
            if self.player_has_bet:
                self.status_label.config(text=f"Zakład przyjęty · runda ruszy za {self.countdown}s.", fg=WHITE)
            else:
                self.status_label.config(text=f"Obstawiaj teraz · runda ruszy za {self.countdown}s.", fg=WHITE)
            self.graph_caption.config(text=f"POSTAW ZAKŁAD  ·  START ZA {self.countdown}s")
            self.phase_badge.config(text=f"ZAKŁADY · {self.countdown}s", fg=BLUE)
            self.refresh_controls()
            self.render_graph()
            self.timer_id = self.root.after(1000, self._betting_tick)
            return
        self._start_flight()

    def _start_flight(self):
        self.timer_id = None
        self.phase = "running"
        self.crash_point = draw_crash_point()
        self.current_multiplier = 100
        self.sim_elapsed = 0.0
        self.last_tick_time = time.perf_counter()
        self.stats["rounds"] += 1
        self.phase_badge.config(text="W LOCIE", fg=CYAN)
        if self.player_has_bet:
            self.status_label.config(text="Wykres rośnie · wypłać, zanim nastąpi crash.", fg=CYAN)
            self.graph_caption.config(text="WYKRES ROŚNIE  ·  MOŻESZ WYPŁACIĆ")
        else:
            self.status_label.config(text="Runda trwa bez Twojej stawki · następna otworzy się po crashu.", fg=SOFT)
            self.graph_caption.config(text="OBSERWUJ LOT  ·  NASTĘPNA RUNDA ZA CHWILĘ")
        self._save_game()
        self.refresh_controls()
        self._tick()

    def cancel_bet(self):
        if self.phase != "betting" or not self.player_has_bet:
            return
        self.casino.bankroll = round(self.bankroll+self.round_bet/100, 2)
        self.stats["staked"] = max(0, self.stats["staked"]-self.round_bet)
        self.player_has_bet = False
        self.round_bet = 0
        self._save_game()
        self._save_wallet()
        self.status_label.config(text="Zakład anulowany · saldo zwrócone. Możesz zmienić stawkę przed startem.", fg=SOFT)
        self.graph_caption.config(text=f"POSTAW ZAKŁAD  ·  START ZA {self.countdown}s")
        self.phase_badge.config(text="ZAKŁADY OTWARTE", fg=CYAN)
        self.refresh_controls()
        self.render_graph()

    def toggle_turbo(self):
        self.turbo = not self.turbo
        if self.phase == "running":
            self.last_tick_time = time.perf_counter()
        self._save_game()
        self.refresh_controls()

    def _advance_multiplier(self) -> int:
        now = time.perf_counter()
        speed = 6.0 if self.turbo else 1.0
        self.sim_elapsed += max(0.0, now-self.last_tick_time)*speed
        self.last_tick_time = now
        return multiplier_at(self.sim_elapsed)

    def _tick(self):
        if self.phase != "running":
            return
        self.current_multiplier = self._advance_multiplier()
        if self.current_multiplier >= self.crash_point:
            self._crash()
            return
        target = None
        if self.player_has_bet and not self.player_cashed and self.auto_var.get():
            try:
                target = parse_target(self.auto_var_entry.get())
            except ValueError:
                target = None
        if target and self.current_multiplier >= target:
            self.current_multiplier = target
            self.cash_out(automatic=True)
            if self.phase == "running":
                self.timer_id = self.root.after(32, self._tick)
            return
        self.big_multiplier.config(text=fmt_multiplier(self.current_multiplier),
                                   fg=GREEN if self.player_cashed else WHITE)
        self.cashout_button.config(text=f"CASH OUT  ·  {fmt_multiplier(self.current_multiplier)}",
                                   state="normal" if self.player_has_bet and not self.player_cashed and self.current_multiplier >= 101 else "disabled")
        if self.player_cashed:
            self.payout_label.config(text=(f"Zabezpieczono {self._money(payout_cents(self.round_bet, self.cashout_multiplier))} "
                                           f"przy {fmt_multiplier(self.cashout_multiplier)}  ·  lot trwa: {fmt_multiplier(self.current_multiplier)}"))
            self.graph_caption.config(text=f"WYPŁACONO PRZY {fmt_multiplier(self.cashout_multiplier)}  ·  LOT DALEJ")
        elif self.player_has_bet:
            self.payout_label.config(text=f"Jeśli wypłacisz teraz: {self._money(payout_cents(self.round_bet, self.current_multiplier))}")
        else:
            self.payout_label.config(text=f"Obserwujesz bez zakładu  ·  {fmt_multiplier(self.current_multiplier)}")
        self.render_graph()
        self.timer_id = self.root.after(32, self._tick)

    def cash_out(self, automatic: bool = False):
        if self.phase != "running" or not self.player_has_bet or self.player_cashed:
            return
        current = self._advance_multiplier()
        if current >= self.crash_point:
            self.current_multiplier = self.crash_point
            self._crash()
            return
        if automatic:
            try:
                target = parse_target(self.auto_var_entry.get())
            except ValueError:
                return
            if current < target:
                return
            current = target
        self.current_multiplier = current
        payout = payout_cents(self.round_bet, current)
        profit = payout-self.round_bet
        self.casino.bankroll = round(self.bankroll+payout/100, 2)
        self.stats["cashouts"] += 1
        self.stats["returned"] += payout
        self.stats["best"] = max(self.stats["best"], current)
        self.last_profit = profit
        self.player_cashed = True
        self.cashout_multiplier = current
        self._save_game()
        self._save_wallet()
        self.phase_badge.config(text="WYPŁACONO  ·  LOT TRWA", fg=GREEN)
        self.big_multiplier.config(text=fmt_multiplier(current), fg=GREEN)
        self.graph_caption.config(text=("AUTO CASH-OUT" if automatic else "CASH-OUT")+
                                  f"  ·  +{self._money(profit)}  ·  LOT TRWA", fg=GREEN)
        self.status_label.config(text=f"Odebrano {self._money(payout)} przy {fmt_multiplier(current)} · wykres leci dalej.", fg=GREEN)
        self.payout_label.config(text=f"Wypłata zabezpieczona: {self._money(payout)}  ·  zysk: {self._money(profit)}")
        if self.sound_enabled:
            play_effect("win")
        self._show_toast(f"CASH OUT  +{self._money(profit)}", GREEN)
        self.refresh_controls()
        self.render_graph()

    def _crash(self):
        if self.phase != "running":
            return
        self.current_multiplier = self.crash_point
        self.sim_elapsed = self._elapsed_to_multiplier(self.crash_point)
        self.phase = "finished"
        lost_bet = self.player_has_bet and not self.player_cashed
        if lost_bet:
            self.stats["busts"] += 1
            self.last_profit = -self.round_bet
        self._record_crash(self.crash_point)
        self._save_game()
        self.phase_badge.config(text="CRASH  ·  WYPŁACONO" if self.player_cashed else "CRASH", fg=GREEN if self.player_cashed else RED)
        self.big_multiplier.config(text=fmt_multiplier(self.crash_point), fg=RED)
        if lost_bet:
            self.graph_caption.config(text=f"CRASH  ·  −{self._money(self.round_bet)}", fg=RED)
            self.status_label.config(text=f"Wykres pękł przy {fmt_multiplier(self.crash_point)}. Stawka przepadła.", fg=RED)
            self.payout_label.config(text="Wypłata: 0,00 zł  ·  stawka utracona")
            self._show_toast(f"CRASH  ·  −{self._money(self.round_bet)}", RED)
        elif self.player_cashed:
            self.graph_caption.config(text=f"WYKRES PĘKŁ PRZY {fmt_multiplier(self.crash_point)}  ·  WYPŁATA ZABEZPIECZONA", fg=GREEN)
            self.status_label.config(text=f"Crash przy {fmt_multiplier(self.crash_point)} · odebrana wcześniej wypłata pozostaje na saldzie.", fg=GREEN)
            self.payout_label.config(text=f"Crash: {fmt_multiplier(self.crash_point)}  ·  cash-out: {fmt_multiplier(self.cashout_multiplier)}")
        else:
            self.graph_caption.config(text=f"CRASH PRZY {fmt_multiplier(self.crash_point)}", fg=RED)
            self.status_label.config(text=f"Runda bez stawki zakończyła się przy {fmt_multiplier(self.crash_point)}.", fg=SOFT)
            self.payout_label.config(text="Bez zakładu · żadna kwota nie została pobrana.")
        if self.sound_enabled:
            play_effect("ball")
        self.refresh_controls()
        self.render_graph()
        self.timer_id = self.root.after(1900, self._begin_betting)

    def _record_crash(self, value: int):
        self.history.insert(0, int(value))
        self.history = self.history[:15]
        self._refresh_history()

    def _refresh_history(self):
        if not hasattr(self, "history_strip"):
            return
        for child in self.history_strip.winfo_children():
            child.destroy()
        self.history_labels = []
        if not self.history:
            tk.Label(self.history_strip, text="Historia pojawi się po pierwszej rundzie", bg="#0c1424",
                     fg="#687894", font=("Segoe UI", 8)).pack(side="left", padx=2)
            return
        for value in self.history[:10]:
            color = RED if value < 200 else GOLD if value < 500 else GREEN
            label = tk.Label(self.history_strip, text=fmt_multiplier(value), bg="#152034", fg=color,
                             font=("Segoe UI", 8, "bold"), padx=7, pady=5)
            label.pack(side="left", padx=2)
            self.history_labels.append(label)

    def _refresh_stats(self):
        if not hasattr(self, "stats_label"):
            return
        net = self.stats["returned"]-self.stats["staked"]
        self.stats_label.config(text=(f"RUNDA  {self.stats['rounds']}   CASH-OUT  {self.stats['cashouts']}   CRASH  {self.stats['busts']}\n"
                                      f"WYNIK SESJI  {self._money(net)}   NAJLEPSZY  {fmt_multiplier(self.stats['best'])}"))

    def render_graph(self):
        if not hasattr(self, "graph") or not self.graph.winfo_exists():
            return
        canvas = self.graph
        width, height = max(400, canvas.winfo_width()), max(300, canvas.winfo_height())
        canvas.delete("graph")
        canvas.create_rectangle(0, 0, width, height, fill="#091321", outline="", tags="graph")
        left, right, top, bottom = 38, width-28, 28, height-31
        for index in range(7):
            y = top+(bottom-top)*index/6
            canvas.create_line(left, y, right, y, fill="#142238", width=1, tags="graph")
        for index in range(9):
            x = left+(right-left)*index/8
            canvas.create_line(x, top, x, bottom, fill="#101d30", width=1, tags="graph")
        canvas.create_line(left, bottom, right, bottom, fill="#344761", width=1, tags="graph")
        color = RED if self.phase == "finished" else GREEN if self.player_cashed else CYAN
        points = []
        if self.phase in ("running", "finished"):
            elapsed = max(0.0, self.sim_elapsed) if self.phase == "running" else self._elapsed_to_multiplier(self.current_multiplier)
            steps = max(2, min(85, int(elapsed*5)+1))
            for step in range(steps+1):
                t = elapsed*step/steps
                multiplier = max(1.0, math.exp(t/5.5))
                x_progress = min(.96, t/28.0)
                y_progress = min(.92, math.log(multiplier)/math.log(120.0))
                x = left+(right-left)*x_progress
                y = bottom-(bottom-top)*y_progress
                points.extend((x, y))
        else:
            points = [left, bottom, left+1, bottom]
        if len(points) >= 4:
            canvas.create_line(*points, fill=color, width=9, smooth=True, splinesteps=18,
                               capstyle="round", joinstyle="round", tags="graph")
            canvas.create_line(*points, fill="#e6fff7" if self.player_cashed else color,
                               width=3, smooth=True, splinesteps=18,
                               capstyle="round", joinstyle="round", tags="graph")
            x, y = points[-2], points[-1]
            canvas.create_oval(x-10, y-10, x+10, y+10, fill=color, outline="#effffb", width=2, tags="graph")
            if self.phase == "running":
                canvas.create_text(x, y-24, text="✦", fill=WHITE,
                                   font=("Segoe UI Symbol", 16, "bold"), tags="graph")
        if self.phase == "finished":
            canvas.create_line(points[-2], top+5, points[-2], bottom, fill=RED,
                               width=2, dash=(4, 4), tags="graph")

    @staticmethod
    def _elapsed_to_multiplier(value: int) -> float:
        return max(0.0, 5.5*math.log(max(1.0, value/100)))

    def _show_toast(self, text: str, color: str):
        if self.toast is not None:
            try:
                self.toast.destroy()
            except tk.TclError:
                pass
        self.toast = tk.Frame(self.root, bg="#101a2d", highlightbackground=color, highlightthickness=2)
        self.toast.place(relx=.5, rely=.45, anchor="center")
        tk.Label(self.toast, text=text, bg="#101a2d", fg=color, padx=24, pady=15,
                 font=("Segoe UI", 18, "bold")).pack()
        current = self.toast
        self.root.after(1900, lambda: current.destroy() if current.winfo_exists() else None)

    def toggle_fullscreen(self, _event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)
        return "break"

    def exit_fullscreen(self, _event=None):
        if self.fullscreen:
            self.fullscreen = False
            self.root.attributes("-fullscreen", False)
            return "break"

    def close_app(self):
        if self.phase == "running" and self.player_has_bet and not self.player_cashed:
            messagebox.showinfo("Runda trwa", "Poczekaj na crash albo wypłać zakład przed powrotem do lobby.", parent=self.root)
            return
        if self.phase == "betting" and self.player_has_bet:
            self.cancel_bet()
        if self.timer_id:
            try:
                self.root.after_cancel(self.timer_id)
            except tk.TclError:
                pass
        self._save_game()
        self.root.destroy()
        self.casino.return_to_lobby()
