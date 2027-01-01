"""Animated fixed-odds horse racing for the Silesian Casino desktop app."""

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
GREEN = "#57d6a4"
CYAN = "#72e8ff"
BLUE = "#79a8ff"
SOFT = "#a9b6d2"
RED = "#fa6d7f"
RTP = Fraction(95, 100)
BET_PRESETS = (10, 50, 100, 200, 500, 1000, 2500, 5000, 10000)
HORSE_PROFILES = (
    ("Złoty Galop", "#9b5838", "#f1bf58", 1.65),
    ("Nocny Tancerz", "#433d3d", "#9564d8", 1.42),
    ("Srebrna Strzała", "#aeb9c4", "#58bce8", 1.22),
    ("Burzowa Łapa", "#684534", "#e76a65", 1.03),
    ("Miedziany Wiatr", "#744c35", "#d88b47", .88),
    ("Błękitny Piorun", "#282f3b", "#4bd2ba", .72),
)


def parse_stake(text: str) -> int:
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


def return_cents(stake_cents: int, odds_cents: int) -> int:
    value = Fraction(stake_cents*odds_cents, 100)
    return (2*value.numerator+value.denominator)//(2*value.denominator)


def fmt_odds(odds_cents: int) -> str:
    return f"{odds_cents//100},{odds_cents%100:02d}×"


def make_field(rng=None) -> list[dict]:
    source = rng or random.SystemRandom()
    horses = []
    for index, (name, coat, silks, base) in enumerate(HORSE_PROFILES):
        form = source.uniform(.82, 1.18)
        horses.append({"id": index, "name": name, "coat": coat, "silks": silks,
                       "weight": base*form, "odds": 100, "finish_time": None})
    total = sum(horse["weight"] for horse in horses)
    for horse in horses:
        probability = horse["weight"]/total
        horse["probability"] = probability
        horse["odds"] = max(101, round(float(RTP)/probability*100))
    return horses


def draw_finish_order(horses: list[dict], rng=None) -> list[int]:
    source = rng or random.SystemRandom()
    remaining = list(range(len(horses)))
    order = []
    while remaining:
        total = sum(horses[index]["weight"] for index in remaining)
        draw = source.random()*total
        cumulative = 0.0
        selected = remaining[-1]
        for index in remaining:
            cumulative += horses[index]["weight"]
            if draw < cumulative:
                selected = index
                break
        order.append(selected)
        remaining.remove(selected)
    return order


class HorseRacingApp:
    def __init__(self, root: tk.Toplevel, casino):
        self.root, self.casino = root, casino
        saved = casino.load_game_state("horse_racing", {}) or {}
        self.stake_setting = str(saved.get("stake", "1,00"))
        try:
            parse_stake(self.stake_setting)
        except ValueError:
            self.stake_setting = "1,00"
        self.selected_stake = parse_stake(self.stake_setting)
        self.sound_enabled = bool(saved.get("sound_enabled", True))
        raw_history = saved.get("history", [])
        self.history = raw_history[:12] if isinstance(raw_history, list) else []
        raw_stats = saved.get("stats", {}) if isinstance(saved.get("stats", {}), dict) else {}
        self.stats = {
            "races": max(0, int(raw_stats.get("races", 0))),
            "bets": max(0, int(raw_stats.get("bets", 0))),
            "wins": max(0, int(raw_stats.get("wins", 0))),
            "staked": max(0, int(raw_stats.get("staked", 0))),
            "returned": max(0, int(raw_stats.get("returned", 0))),
            "best": max(0, int(raw_stats.get("best", 0))),
        }

        self.phase = "loading"
        self.countdown = 10
        self.race_number = self.stats["races"]+1
        self.horses = make_field()
        self.tickets: list[dict] = []
        self.race_order: list[int] = []
        self.race_elapsed = 0.0
        self.race_started_at = 0.0
        self.timer_id = None
        self.fullscreen = False
        self.result = None
        self.toast = None
        self.horse_buttons = []
        self.chip_buttons = []

        screen_width, screen_height = root.winfo_screenwidth(), root.winfo_screenheight()
        self.window_width = min(1360, max(720, screen_width-40))
        self.window_height = min(900, max(600, screen_height-50))
        self.compact_layout = self.window_width < 1050
        root.title("Wyścigi konne · Silesian Casino")
        root.geometry(f"{self.window_width}x{self.window_height}")
        root.minsize(min(720, self.window_width), min(560, self.window_height))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close_app)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        self.build_ui()
        self.refresh_controls()
        self.draw_track()
        self.loading_splash = show_loading_screen(root, "horse_racing", duration_ms=1850,
                                                  on_complete=self._open_betting)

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
        self.casino.save_game_state("horse_racing", {
            "stake": self.stake_setting,
            "sound_enabled": self.sound_enabled,
            "history": self.history[:12],
            "stats": self.stats,
        })

    def build_ui(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=22, pady=(14, 8))
        tk.Button(top, text="‹ LOBBY", command=self.close_app, bg="#171f38", fg=WHITE,
                  activebackground=GREEN, activeforeground=BG, relief="flat",
                  font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2").pack(side="left", padx=(0, 13))
        title_box = tk.Frame(top, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text="♞  WYŚCIGI KONNE", bg=BG, fg=WHITE,
                 font=("Segoe UI", 18, "bold")).pack(anchor="w")
        tk.Label(title_box, text="PADOK  ·  KURSY STAŁE  ·  WIELU FAWORYTÓW", bg=BG, fg=GREEN,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.wallet_label = tk.Label(top, text="", bg=BG, fg=GOLD,
                                     font=("Segoe UI", 13, "bold"))
        self.wallet_label.pack(side="right", padx=(8, 0))
        tk.Button(top, text="⛶", command=self.toggle_fullscreen, bg="#171f38", fg=WHITE,
                  activebackground=GREEN, relief="flat", font=("Segoe UI Symbol", 12, "bold"),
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
        self.track_panel = tk.Frame(self.content, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        self.bet_panel = tk.Frame(self.content, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        if self.compact_layout:
            self.track_panel.pack(fill="x", pady=(0, 10))
            self.bet_panel.pack(fill="x")
        else:
            self.track_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
            self.bet_panel.grid(row=0, column=1, sticky="nsew")
            self.content.grid_columnconfigure(0, weight=3, minsize=520)
            self.content.grid_columnconfigure(1, weight=2, minsize=330)
            self.content.grid_rowconfigure(0, weight=1)
        self.build_track_panel()
        self.build_bet_panel()
        self.bottom_spacer = tk.Frame(self.body, bg=BG, height=0)
        self.bottom_spacer.pack(fill="both", expand=True)

    def _resize_viewport(self, event):
        height = max(event.height, self.body.winfo_reqheight())
        self.canvas.itemconfigure(self.body_window, width=event.width, height=height)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.draw_track()

    def build_track_panel(self):
        head = tk.Frame(self.track_panel, bg=PANEL)
        head.pack(fill="x", padx=17, pady=(14, 3))
        tk.Label(head, text="PADOK  ·  WYŚCIG NR", bg=PANEL, fg=GREEN,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.race_badge = tk.Label(head, text="ZAKŁADY OTWARTE", bg="#132438", fg=CYAN,
                                   font=("Segoe UI", 8, "bold"), padx=9, pady=4)
        self.race_badge.pack(side="right")
        self.race_number_label = tk.Label(self.track_panel, text="", bg=PANEL, fg=SOFT,
                                          font=("Segoe UI", 8, "bold"))
        self.race_number_label.pack(anchor="w", padx=17, pady=(0, 4))
        self.track = tk.Canvas(self.track_panel, bg="#102218", highlightthickness=0, height=440)
        self.track.pack(fill="both", expand=True, padx=12, pady=(3, 5))
        self.track.bind("<Configure>", lambda _event: self.draw_track())
        self.track.bind("<Button-1>", self._track_click)
        self.track.bind("<Button-3>", self._track_right_click)
        tk.Label(self.track_panel, text="Kliknij pas konia, aby postawić wybrany żeton · prawy klik cofa ostatni zakład",
                 bg=PANEL, fg="#8190a8", font=("Segoe UI", 8)).pack(anchor="w", padx=16, pady=(0, 5))
        self.result_label = tk.Label(self.track_panel, text="", bg="#0c1424", fg=GOLD,
                                     font=("Segoe UI", 12, "bold"), padx=10, pady=8)
        self.result_label.pack(fill="x", padx=12, pady=(0, 8))
        history_panel = tk.Frame(self.track_panel, bg="#0c1424")
        history_panel.pack(fill="x", padx=12, pady=(0, 12))
        tk.Label(history_panel, text="OSTATNIE WYNIKI", bg="#0c1424", fg=SOFT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(7, 4))
        self.history_frame = tk.Frame(history_panel, bg="#0c1424")
        self.history_frame.pack(fill="x", padx=7, pady=(0, 7))
        self._refresh_history()

    def build_bet_panel(self):
        pad = 15
        tk.Label(self.bet_panel, text="OBSTAWIANIE", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=pad, pady=(14, 7))
        clock_row = tk.Frame(self.bet_panel, bg=PANEL)
        clock_row.pack(fill="x", padx=pad, pady=(0, 7))
        self.countdown_label = tk.Label(clock_row, text="Wyścig przygotowuje się…", bg=PANEL, fg=SOFT,
                                        font=("Segoe UI", 9, "bold"))
        self.countdown_label.pack(side="left")
        self.pool_label = tk.Label(clock_row, text="", bg=PANEL, fg=GOLD,
                                   font=("Segoe UI", 9, "bold"))
        self.pool_label.pack(side="right")
        self.status_label = tk.Label(self.bet_panel, text="", bg=PANEL, fg=SOFT,
                                     wraplength=300, justify="left", font=("Segoe UI", 8, "bold"))
        self.status_label.pack(fill="x", padx=pad, pady=(0, 7))

        tk.Label(self.bet_panel, text="WYBIERZ STAWKĘ", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=pad, pady=(0, 3))
        self.stake_var = tk.StringVar(value=self.stake_setting)
        chip_grid = tk.Frame(self.bet_panel, bg=PANEL)
        chip_grid.pack(fill="x", padx=pad)
        for index, amount in enumerate(BET_PRESETS):
            button = tk.Button(chip_grid, text=self._money(amount).replace(" zł", ""),
                               command=lambda value=amount: self.select_stake(value),
                               bg="#1a2540", fg=WHITE, activebackground="#253c5c", relief="flat",
                               font=("Segoe UI", 8, "bold"), padx=5, pady=5, cursor="hand2")
            button.grid(row=index//3, column=index%3, sticky="ew", padx=2, pady=2)
            chip_grid.grid_columnconfigure(index%3, weight=1)
            self.chip_buttons.append((amount, button))
        entry_row = tk.Frame(self.bet_panel, bg=PANEL)
        entry_row.pack(fill="x", padx=pad, pady=(4, 8))
        self.stake_entry = ttk.Entry(entry_row, textvariable=self.stake_var, width=10,
                                     font=("Segoe UI", 10))
        self.stake_entry.pack(side="left", ipady=3)
        tk.Label(entry_row, text="zł za kliknięcie", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8)).pack(side="left", padx=7)
        self.sound_var = tk.BooleanVar(value=self.sound_enabled)
        tk.Checkbutton(self.bet_panel, text="Efekty dźwiękowe", variable=self.sound_var,
                       command=self._sound_changed, bg=PANEL, fg=SOFT, activebackground=PANEL,
                       activeforeground=WHITE, selectcolor="#202d4d",
                       font=("Segoe UI", 8)).pack(anchor="w", padx=pad, pady=(0, 5))

        tk.Label(self.bet_panel, text="WYBIERZ KONIA · KURS DZIESIĘTNY", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=pad, pady=(1, 4))
        self.horse_list = tk.Frame(self.bet_panel, bg=PANEL)
        self.horse_list.pack(fill="x", padx=pad)
        self.horse_buttons = []
        for index in range(len(self.horses)):
            row = tk.Button(self.horse_list, text="", command=lambda horse=index: self.place_bet(horse),
                            bg="#19243a", fg=WHITE, activebackground="#263a55", relief="flat",
                            anchor="w", justify="left", font=("Segoe UI", 8, "bold"),
                            padx=9, pady=5, cursor="hand2")
            row.pack(fill="x", pady=2)
            row.bind("<Button-3>", lambda event, horse=index: self.undo_horse_bet(horse))
            self.horse_buttons.append(row)

        actions = tk.Frame(self.bet_panel, bg=PANEL)
        actions.pack(fill="x", padx=pad, pady=(5, 6))
        self.undo_button = tk.Button(actions, text="COFNIJ ŻETON", command=self.undo_last_bet,
                                     bg="#26334d", fg=SOFT, activebackground="#354766", relief="flat",
                                     font=("Segoe UI", 8, "bold"), padx=8, pady=6, cursor="hand2")
        self.undo_button.pack(side="left", expand=True, fill="x", padx=(0, 4))
        self.clear_button = tk.Button(actions, text="ZWRÓĆ WSZYSTKIE", command=self.clear_bets,
                                      bg="#382630", fg="#ef9cac", activebackground="#553440", relief="flat",
                                      font=("Segoe UI", 8, "bold"), padx=8, pady=6, cursor="hand2")
        self.clear_button.pack(side="left", expand=True, fill="x", padx=(4, 0))
        self.summary_label = tk.Label(self.bet_panel, text="", bg="#0b1120", fg=WHITE,
                                      justify="left", anchor="w", font=("Segoe UI", 9, "bold"),
                                      padx=10, pady=8)
        self.summary_label.pack(fill="x", padx=pad, pady=(3, 5))
        self.stats_label = tk.Label(self.bet_panel, text="", bg="#0b1120", fg=SOFT,
                                    justify="left", font=("Segoe UI", 8), padx=10, pady=6)
        self.stats_label.pack(fill="x", padx=pad, pady=(2, 8))
        tk.Label(self.bet_panel, text="Każdy koń to osobny zakład na zwycięstwo. Kurs dziesiętny zawiera stawkę i blokuje się przy postawieniu · RTP 95%.",
                 bg=PANEL, fg="#71819d", wraplength=300, justify="left",
                 font=("Segoe UI", 7)).pack(anchor="w", padx=pad, pady=(0, 10))

    def select_stake(self, cents: int):
        self.stake_setting = f"{cents//100},{cents%100:02d}"
        self.selected_stake = cents
        self.stake_var.set(self.stake_setting)
        self._refresh_chip_buttons()
        self._refresh_bet_summary()

    def _refresh_chip_buttons(self):
        if not self.chip_buttons:
            return
        normalized = self.stake_var.get().strip().replace(",", ".")
        for amount, button in self.chip_buttons:
            selected = normalized == f"{amount/100:.2f}"
            button.configure(bg=GOLD if selected else "#1a2540", fg=BG if selected else WHITE,
                             state="normal" if self.phase == "betting" else "disabled")

    def _sound_changed(self):
        self.sound_enabled = bool(self.sound_var.get())
        self._save_game()

    def _selected_stake_cents(self) -> int:
        cents = parse_stake(self.stake_var.get())
        self.stake_setting = self.stake_var.get()
        self.selected_stake = cents
        return cents

    def _open_betting(self):
        if not self.root.winfo_exists():
            return
        self.timer_id = None
        self.phase = "betting"
        self.countdown = 10
        self.tickets.clear()
        self.result = None
        self.horses = make_field()
        self.race_order = []
        self.race_number = self.stats["races"]+1
        self.race_elapsed = 0.0
        self.result_label.config(text="")
        self.race_number_label.config(text=f"WYŚCIG {self.race_number:03d}  ·  6 KONI  ·  START ZA {self.countdown}s")
        self.race_badge.config(text="ZAKŁADY OTWARTE", fg=CYAN)
        self.countdown_label.config(text=f"Przyjmujemy zakłady · {self.countdown}s", fg=CYAN)
        self.status_label.config(text="Postaw na jednego lub kilka koni. Prawy klik cofa zakład.", fg=WHITE)
        self._render_horse_buttons()
        self._refresh_bet_summary()
        self.refresh_controls()
        self.draw_track()
        self.timer_id = self.root.after(1000, self._betting_tick)

    def _betting_tick(self):
        if self.phase != "betting":
            return
        self.timer_id = None
        self.countdown -= 1
        if self.countdown <= 0:
            self._start_race()
            return
        self.countdown_label.config(text=f"Przyjmujemy zakłady · {self.countdown}s")
        self.status_label.config(text=(f"Zakładów: {len(self.tickets)} · możesz jeszcze dodać lub cofnąć bilet."
                                       if self.tickets else "Obstawiaj teraz albo oglądaj wyścig bez stawki."), fg=WHITE)
        self.race_number_label.config(text=f"WYŚCIG {self.race_number:03d}  ·  START ZA {self.countdown}s")
        self.refresh_controls()
        self.timer_id = self.root.after(1000, self._betting_tick)

    def place_bet(self, horse_index: int):
        if self.phase != "betting":
            return
        try:
            stake = self._selected_stake_cents()
            if stake > round(self.bankroll*100):
                raise ValueError("Nie masz wystarczającego salda na tę stawkę.")
        except ValueError as error:
            messagebox.showerror("Nieprawidłowa stawka", str(error), parent=self.root)
            return
        horse = self.horses[horse_index]
        ticket = {"horse": horse_index, "stake": stake, "odds": horse["odds"]}
        self.tickets.append(ticket)
        self.casino.bankroll = round(self.bankroll-stake/100, 2)
        self.stats["bets"] += 1
        self.stats["staked"] += stake
        self._save_game()
        self._save_wallet()
        self._render_horse_buttons()
        self._refresh_bet_summary()
        self.status_label.config(text=f"Postawiono {self._money(stake)} na {horse['name']} po kursie {fmt_odds(ticket['odds'])}.", fg=GREEN)
        if self.sound_enabled:
            play_effect("chip")

    def undo_horse_bet(self, horse_index: int):
        if self.phase != "betting":
            return
        index = next((position for position in range(len(self.tickets)-1, -1, -1)
                      if self.tickets[position]["horse"] == horse_index), None)
        if index is None:
            return
        ticket = self.tickets.pop(index)
        self.casino.bankroll = round(self.bankroll+ticket["stake"]/100, 2)
        self.stats["staked"] = max(0, self.stats["staked"]-ticket["stake"])
        self.stats["bets"] = max(0, self.stats["bets"]-1)
        self._save_game()
        self._save_wallet()
        self._render_horse_buttons()
        self._refresh_bet_summary()
        self.status_label.config(text=f"Cofnięto zakład na {self.horses[horse_index]['name']} · środki wróciły na saldo.", fg=SOFT)

    def undo_last_bet(self):
        if self.tickets:
            self.undo_horse_bet(self.tickets[-1]["horse"])

    def clear_bets(self):
        if self.phase != "betting" or not self.tickets:
            return
        total = sum(ticket["stake"] for ticket in self.tickets)
        ticket_count = len(self.tickets)
        self.casino.bankroll = round(self.bankroll+total/100, 2)
        self.stats["staked"] = max(0, self.stats["staked"]-total)
        self.stats["bets"] = max(0, self.stats["bets"]-ticket_count)
        self.tickets.clear()
        self._save_game()
        self._save_wallet()
        self._render_horse_buttons()
        self._refresh_bet_summary()
        self.status_label.config(text=f"Wycofano wszystkie zakłady · zwrot {self._money(total)}.", fg=SOFT)

    def _render_horse_buttons(self):
        if not self.horse_buttons:
            return
        totals = {index: 0 for index in range(len(self.horses))}
        for ticket in self.tickets:
            totals[ticket["horse"]] += ticket["stake"]
        for index, horse in enumerate(self.horses):
            label = (f"{index+1}   {horse['name']}\n      {fmt_odds(horse['odds'])}   ·   Twój zakład: {self._money(totals[index])}")
            self.horse_buttons[index].configure(text=label, bg="#1c2a3d" if totals[index] else "#19243a",
                                                fg=horse["silks"], state="normal" if self.phase == "betting" else "disabled")

    def _refresh_bet_summary(self):
        if not hasattr(self, "summary_label"):
            return
        total = sum(ticket["stake"] for ticket in self.tickets)
        if self.phase == "result" and self.result is not None:
            potential = sum(return_cents(ticket["stake"], ticket["odds"])
                            for ticket in self.tickets if ticket["horse"] == self.result)
            detail = f"Wypłata  {self._money(potential)}  ·  wynik  {self._money(potential-total)}"
        else:
            detail = "Możliwa wypłata zależy od konia, który wygra."
        self.summary_label.config(text=f"BILETY  {len(self.tickets)}  ·  ŁĄCZNA STAWKA  {self._money(total)}\n{detail}")
        self.pool_label.config(text=f"PULA  {self._money(total)}")
        self.undo_button.config(state="normal" if self.phase == "betting" and self.tickets else "disabled")
        self.clear_button.config(state="normal" if self.phase == "betting" and self.tickets else "disabled")

    def _track_click(self, event):
        horse = self._lane_at(event.y)
        if horse is not None and self.phase == "betting":
            self.place_bet(horse)

    def _track_right_click(self, event):
        horse = self._lane_at(event.y)
        if horse is not None:
            self.undo_horse_bet(horse)

    def _lane_at(self, y: int):
        height = max(300, self.track.winfo_height())
        top, bottom = 24, height-22
        lane_height = (bottom-top)/len(self.horses)
        index = int((y-top)/lane_height)
        return index if 0 <= index < len(self.horses) else None

    def _start_race(self):
        self.phase = "racing"
        self.race_order = draw_finish_order(self.horses)
        for rank, horse_index in enumerate(self.race_order):
            self.horses[horse_index]["finish_time"] = 8.2+rank*.72+random.SystemRandom().uniform(0, .28)
        self.race_elapsed = 0.0
        self.race_started_at = time.perf_counter()
        self.race_badge.config(text="WYŚCIG TRWA", fg=GREEN)
        self.countdown_label.config(text="Ruszyły! Zobacz, kto pierwszy na mecie.", fg=GREEN)
        self.status_label.config(text="Zakłady zamknięte · konie są już na torze.", fg=GREEN)
        self.race_number_label.config(text=f"WYŚCIG {self.race_number:03d}  ·  POWODZENIA")
        self._render_horse_buttons()
        self.refresh_controls()
        self._race_tick()

    def _race_tick(self):
        if self.phase != "racing":
            return
        self.race_elapsed = time.perf_counter()-self.race_started_at
        self.draw_track()
        last_finish = max(horse["finish_time"] for horse in self.horses)
        if self.race_elapsed >= last_finish+.65:
            self._finish_race()
            return
        self.timer_id = self.root.after(32, self._race_tick)

    def _finish_race(self):
        self.phase = "result"
        self.result = self.race_order[0]
        winner = self.horses[self.result]
        total_stake = sum(ticket["stake"] for ticket in self.tickets)
        payout = sum(return_cents(ticket["stake"], ticket["odds"])
                     for ticket in self.tickets if ticket["horse"] == self.result)
        net = payout-total_stake
        if payout:
            self.casino.bankroll = round(self.bankroll+payout/100, 2)
            self.stats["wins"] += 1
            self.stats["returned"] += payout
            self.stats["best"] = max(self.stats["best"], payout)
            if self.sound_enabled:
                play_effect("win")
            if net > 0:
                self._show_toast(f"WYNIK  +{self._money(net)}", GREEN)
            else:
                self._show_toast(f"WYPŁATA  {self._money(payout)}", GOLD)
        history_entry = {"race": self.race_number, "winner": winner["name"], "odds": winner["odds"]}
        self.history.insert(0, history_entry)
        self.history = self.history[:12]
        self.stats["races"] += 1
        self._save_game()
        if payout:
            self._save_wallet()
        self.result_label.config(text=f"🏆  {winner['name']} WYGRYWA  ·  KURS {fmt_odds(winner['odds'])}"
                                      + (f"  ·  WYPŁATA {self._money(payout)}  ·  WYNIK {self._money(net)}" if payout else ""),
                                 fg=GREEN if payout else GOLD)
        self.race_badge.config(text="META", fg=GOLD)
        self.countdown_label.config(text=f"Wyścig zakończony · kolejny padok za chwilę.", fg=SOFT)
        self.status_label.config(text=f"Zwycięzca: {winner['name']} · kurs {fmt_odds(winner['odds'])}.",
                                 fg=GREEN if payout else SOFT)
        self._refresh_history()
        self._refresh_bet_summary()
        self._render_horse_buttons()
        self.refresh_controls()
        self.draw_track()
        self.timer_id = self.root.after(2600, self._open_betting)

    def _refresh_history(self):
        if not hasattr(self, "history_frame"):
            return
        for child in self.history_frame.winfo_children():
            child.destroy()
        if not self.history:
            tk.Label(self.history_frame, text="Lista wyników pojawi się po pierwszym wyścigu.",
                     bg="#0c1424", fg="#71819d", font=("Segoe UI", 8)).pack(anchor="w", padx=3)
            return
        for index, entry in enumerate(self.history[:6]):
            label = tk.Label(self.history_frame,
                             text=f"{entry.get('race', 0):03d}  {entry.get('winner', '—')}  {fmt_odds(int(entry.get('odds', 100)))}",
                             bg="#14233a", fg=GOLD if index == 0 else SOFT,
                             font=("Segoe UI", 8, "bold"), padx=8, pady=5)
            label.grid(row=index//3, column=index%3, sticky="ew", padx=2, pady=2)
            self.history_frame.grid_columnconfigure(index%3, weight=1)

    def _refresh_stats(self):
        if not hasattr(self, "stats_label"):
            return
        net = self.stats["returned"]-self.stats["staked"]
        self.stats_label.config(text=(f"WYŚCIGI  {self.stats['races']}   BILETY  {self.stats['bets']}   TRAFIONE  {self.stats['wins']}\n"
                                      f"WYNIK SESJI  {self._money(net)}   NAJWIĘKSZA WYPŁATA  {self._money(self.stats['best'])}"))

    def refresh_controls(self):
        if not hasattr(self, "bet_panel"):
            return
        self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")
        self.stake_entry.configure(state="normal" if self.phase == "betting" else "disabled")
        for amount, button in self.chip_buttons:
            selected = self.stake_var.get().strip().replace(",", ".") == f"{amount/100:.2f}"
            button.configure(bg=GOLD if selected else "#1a2540", fg=BG if selected else WHITE,
                             state="normal" if self.phase == "betting" else "disabled")
        self._refresh_bet_summary()
        if self.phase == "betting":
            self.countdown_label.config(text=f"Przyjmujemy zakłady · {self.countdown}s", fg=CYAN)
        elif self.phase == "racing":
            self.countdown_label.config(text="Wyścig w toku · pasy zakładów są zamknięte.", fg=GREEN)
        self._refresh_stats()

    def draw_track(self):
        if not hasattr(self, "track") or not self.track.winfo_exists():
            return
        width, height = max(480, self.track.winfo_width()), max(350, self.track.winfo_height())
        self.track.delete("all")
        top, bottom = 23, height-22
        lane_height = (bottom-top)/len(self.horses)
        name_x, odds_x = 12, 125
        start_x, finish_x = min(220, width*.38), width-34
        self.track.create_rectangle(0, 0, width, height, fill="#102218", outline="")
        for index in range(len(self.horses)):
            lane_top = top+lane_height*index+1
            lane_bottom = top+lane_height*(index+1)-1
            lane_color = "#173125" if index%2 == 0 else "#142a22"
            self.track.create_rectangle(0, lane_top, width, lane_bottom, fill=lane_color, outline="")
        for line in range(7):
            y = top+lane_height*line
            self.track.create_line(start_x, y, finish_x, y, fill="#4e6749", width=1)
        self.track.create_line(start_x, top, start_x, bottom, fill="#d5c996", width=2, dash=(3, 3))
        self.track.create_line(finish_x, top, finish_x, bottom, fill="#f2ead0", width=5)
        for lane in range(len(self.horses)):
            stripe_top = top+lane*lane_height
            stripe_bottom = top+(lane+1)*lane_height
            stripe_color = "#f2ead0" if lane%2 == 0 else "#1c2a20"
            self.track.create_rectangle(finish_x-4, stripe_top, finish_x, stripe_bottom,
                                        fill=stripe_color, outline="")
            self.track.create_rectangle(finish_x, stripe_top, finish_x+4, stripe_bottom,
                                        fill="#1c2a20" if lane%2 == 0 else "#f2ead0", outline="")
        self.track.create_text(start_x, 10, text="START", fill="#9ba88f", font=("Segoe UI", 7, "bold"))
        self.track.create_text(finish_x, 10, text="META", fill=GOLD, font=("Segoe UI", 7, "bold"))
        for index, horse in enumerate(self.horses):
            y = top+lane_height*(index+.5)
            self.track.create_text(name_x, y, text=f"{index+1:02d}  {horse['name']}", anchor="w",
                                   fill=horse["silks"], font=("Segoe UI", 8, "bold"))
            self.track.create_text(odds_x, y, text=fmt_odds(horse["odds"]), anchor="w",
                                   fill=GOLD, font=("Segoe UI", 8, "bold"))
            progress = 0.0
            if self.phase == "racing":
                progress = min(1.0, self.race_elapsed/max(.1, horse["finish_time"]))
            elif self.phase == "result":
                progress = 1.0
            gallop = math.sin(self.race_elapsed*17+index*1.7)*3 if self.phase == "racing" else 0
            x = start_x+25+(finish_x-start_x-58)*progress
            self._draw_horse(x, y+gallop, horse, index, self.phase == "racing")
            bet_total = sum(ticket["stake"] for ticket in self.tickets if ticket["horse"] == index)
            if bet_total:
                self.track.create_oval(start_x+6, y-5, start_x+16, y+5, fill=GOLD, outline="#fff0c1")
        if self.phase == "result" and self.result is not None:
            winner_y = top+lane_height*(self.result+.5)
            self.track.create_rectangle(finish_x-4, winner_y-lane_height*.35,
                                        finish_x+4, winner_y+lane_height*.35,
                                        fill=GOLD, outline="#fff2bd")

    def _draw_horse(self, x: float, y: float, horse: dict, index: int, running: bool):
        track = self.track
        coat, silks = horse["coat"], horse["silks"]
        gait = math.sin(self.race_elapsed*17+index*1.7) if running else 0
        # Compact vector horse and jockey, redrawn each animation frame.
        track.create_oval(x-22, y-8, x+9, y+8, fill=coat, outline="#171b1b", width=1)
        track.create_polygon(x+2, y-4, x+9, y-18, x+20, y-16, x+15, y-2,
                             fill=coat, outline="#171b1b")
        track.create_oval(x+16, y-21, x+27, y-14, fill=coat, outline="#171b1b")
        track.create_line(x-21, y-1, x-30, y-9+gait*3, fill=coat, width=3, smooth=True)
        for leg_index, origin_x in enumerate((x-15, x-3, x+4, x+9)):
            swing = gait*7*(1 if leg_index%2 else -1)
            track.create_line(origin_x, y+5, origin_x+swing, y+17, fill="#302622", width=3)
            track.create_line(origin_x+swing, y+17, origin_x+swing+2, y+20, fill="#302622", width=2)
        track.create_polygon(x-9, y-8, x+2, y-15, x+10, y-8, x+5, y+2,
                             fill=silks, outline="#18202b")
        track.create_oval(x-8, y-22, x, y-14, fill="#f1c69d", outline="")
        track.create_arc(x-10, y-24, x+2, y-14, start=0, extent=180,
                         fill=silks, outline=silks)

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
        if self.phase == "racing" and self.tickets:
            messagebox.showinfo("Wyścig trwa", "Poczekaj na metę, zanim wrócisz do lobby.", parent=self.root)
            return
        if self.phase == "betting" and self.tickets:
            self.clear_bets()
        if self.timer_id:
            try:
                self.root.after_cancel(self.timer_id)
            except tk.TclError:
                pass
        self._save_game()
        self.root.destroy()
        self.casino.return_to_lobby()
