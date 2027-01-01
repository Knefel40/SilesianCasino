"""Mines: a configurable 5x5 pick-and-cash-out game for Silesian Casino."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
import math
import random
import tkinter as tk
from tkinter import messagebox, ttk

from blackjack import BG, GOLD, MUTED, RED, WHITE, format_amount
from audio_effects import play_effect
from loading_screen import show_loading_screen


FELT = "#101a32"
PANEL = "#111a30"
EDGE = "#2c3c62"
CYAN = "#72e8ff"
PURPLE = "#a394ff"
SOFT = "#c2cce3"
GEM_BG = "#153b50"
MINE_BG = "#512638"
RTP = Fraction(97, 100)
BET_PRESETS = ("0,10", "0,20", "0,50", "1,00", "2,00", "5,00", "10,00", "25,00", "50,00", "100,00")


def parse_bet(text: str) -> int:
    try:
        value = Decimal(str(text).strip().replace(" ", "").replace(",", "."))
    except InvalidOperation as error:
        raise ValueError("Podaj prawidłową stawkę w złotych.") from error
    if not value.is_finite():
        raise ValueError("Stawka musi być skończoną kwotą.")
    cents = value*100
    if cents != cents.to_integral_value():
        raise ValueError("Stawka może mieć najwyżej dwa miejsca po przecinku.")
    return int(cents)


def multiplier_for(mines: int, safe_picks: int) -> Fraction:
    """97% RTP multiplier for k safe picks on a 25-cell board."""
    if safe_picks <= 0:
        return Fraction(1, 1)
    safe_cells = 25-mines
    if safe_picks > safe_cells:
        raise ValueError("Nie ma już tylu bezpiecznych pól")
    return RTP*Fraction(math.comb(25, safe_picks), math.comb(safe_cells, safe_picks))


def payout_cents(stake_cents: int, multiplier: Fraction) -> int:
    amount = Fraction(stake_cents)*multiplier
    return (2*amount.numerator+amount.denominator)//(2*amount.denominator)


class MinesApp:
    def __init__(self, root: tk.Toplevel, casino):
        self.root, self.casino = root, casino
        saved = casino.load_game_state("mines", {}) or {}
        self.mine_setting = max(1, min(24, int(saved.get("mines", 3))))
        self.bet_setting = str(saved.get("bet", "1,00"))
        try:
            if parse_bet(self.bet_setting) <= 0:
                raise ValueError
        except (ValueError, InvalidOperation):
            self.bet_setting = "1,00"
        self.auto_cashout_setting = bool(saved.get("auto_cashout_enabled", False))
        self.auto_target_setting = max(1, min(24, int(saved.get("auto_cashout_target", 3))))
        self.sound_enabled = bool(saved.get("sound_enabled", True))
        raw_stats = saved.get("stats", {}) if isinstance(saved.get("stats", {}), dict) else {}
        self.stats = {
            "rounds": max(0, int(raw_stats.get("rounds", 0))),
            "busts": max(0, int(raw_stats.get("busts", 0))),
            "cashouts": max(0, int(raw_stats.get("cashouts", 0))),
            "staked": max(0, int(raw_stats.get("staked", 0))),
            "returned": max(0, int(raw_stats.get("returned", 0))),
        }
        self.phase = "betting"
        self.mine_positions: set[int] = set()
        self.revealed: set[int] = set()
        self.round_mines = self.mine_setting
        self.round_stake = 0
        self.last_return = 0
        self.last_profit = 0
        self.fullscreen = False
        self.cell_buttons: list[tk.Button] = []

        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        self.window_width = min(1120, max(720, screen_width-70))
        self.window_height = min(850, max(520, screen_height-100))
        self.compact_layout = self.window_width < 950
        root.title("Miny · Silesian Casino")
        root.geometry(f"{self.window_width}x{self.window_height}")
        root.minsize(min(760, self.window_width), min(520, self.window_height))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close_app)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        self.build_ui()
        self.render_board()
        self.refresh_controls()
        self.loading_splash = show_loading_screen(root, "mines", duration_ms=1900)

    @property
    def bankroll(self):
        return self.casino.bankroll

    def _save_wallet(self):
        self.casino.save_bankroll()
        self.casino.refresh_wallet()
        if self.wallet_label.winfo_exists():
            self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")

    def _save_game(self):
        self.casino.save_game_state("mines", {
            "mines": self.mine_setting,
            "bet": self.bet_setting,
            "auto_cashout_enabled": self.auto_cashout_setting,
            "auto_cashout_target": self.auto_target_setting,
            "sound_enabled": self.sound_enabled,
            "stats": self.stats,
        })

    def build_ui(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=22, pady=(16, 10))
        tk.Button(top, text="‹ LOBBY", command=self.close_app, bg="#171f38", fg=WHITE,
                  activebackground=CYAN, activeforeground=BG, relief="flat",
                  font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2").pack(side="left", padx=(0, 13))
        title_box = tk.Frame(top, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text="✥  MINY", bg=BG, fg=WHITE,
                 font=("Segoe UI", 19 if self.window_width >= 900 else 16, "bold")).pack(anchor="w")
        tk.Label(title_box, text="KRYPTY • RYZYKO • WYBÓR MOMENTU WYPŁATY", bg=BG, fg=PURPLE,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.wallet_label = tk.Label(top, text="", bg=BG, fg=GOLD,
                                     font=("Segoe UI", 13 if self.window_width >= 900 else 10, "bold"))
        self.wallet_label.pack(side="right", padx=(8, 0))
        tk.Button(top, text="⛶", command=self.toggle_fullscreen, bg="#171f38", fg=WHITE,
                  activebackground=CYAN, relief="flat", font=("Segoe UI Symbol", 12, "bold"),
                  padx=9, pady=5, cursor="hand2").pack(side="right", padx=7)

        viewport = tk.Frame(self.root, bg=BG)
        viewport.pack(fill="both", expand=True, padx=(16, 10), pady=(0, 12))
        self.canvas = tk.Canvas(viewport, bg=BG, highlightthickness=0)
        self.scrollbar = tk.Scrollbar(viewport, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.body = tk.Frame(self.canvas, bg=BG)
        self.body_window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self.body_window, width=event.width))

        # Expand the canvas' embedded frame to the viewport height so the game
        # sits in the middle on fullscreen displays while still scrolling on
        # shorter laptop screens.
        self.top_spacer = tk.Frame(self.body, bg=BG, height=0)
        self.top_spacer.pack(fill="both", expand=True)
        layout = tk.Frame(self.body, bg=BG)
        layout.pack(fill="x", padx=8, pady=(8, 15))
        self.board_panel = tk.Frame(layout, bg=FELT, highlightbackground=EDGE, highlightthickness=1)
        self.control_panel = tk.Frame(layout, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        if self.compact_layout:
            self.board_panel.pack(fill="x", pady=(0, 12))
            self.control_panel.pack(fill="x")
        else:
            self.board_panel.grid(row=0, column=0, sticky="n", padx=(0, 14))
            self.control_panel.grid(row=0, column=1, sticky="new")
            layout.grid_columnconfigure(1, weight=1)
        self.build_board()
        self.build_controls()

        rules = tk.Frame(self.body, bg="#0c1428", highlightbackground=EDGE, highlightthickness=1)
        rules.pack(fill="x", padx=8, pady=(0, 16))
        tk.Label(rules, text="JAK GRAĆ", bg="#0c1428", fg=CYAN,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=13, pady=(9, 3))
        tk.Label(rules, text=("Ustaw stawkę i liczbę min. Rundę rozpoczniesz przyciskiem START albo pierwszym kliknięciem pola. "
                              "Każdy bezpieczny kryształ podnosi mnożnik; kolejne mnożniki i wypłaty widać w panelu. "
                              "Możesz wypłacić po dowolnym bezpiecznym odkryciu; mina kończy rundę i zabiera postawioną stawkę. "
                              "Wypłata zawiera zwrot stawki. Mnożniki są wyliczane z szansy przeżycia przy RTP 97%."),
                 bg="#0c1428", fg=MUTED, wraplength=950, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", padx=13, pady=(0, 10))
        self.bottom_spacer = tk.Frame(self.body, bg=BG, height=0)
        self.bottom_spacer.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._resize_viewport)
        self.bet_var.trace_add("write", lambda *_args: self._refresh_progression())
        self._refresh_stats()

    def _resize_viewport(self, event):
        height = max(event.height, self.body.winfo_reqheight())
        self.canvas.itemconfigure(self.body_window, width=event.width, height=height)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def build_board(self):
        tk.Label(self.board_panel, text="POLE KRYPT  ·  5 × 5", bg=FELT, fg=WHITE,
                 font=("Segoe UI", 14, "bold")).pack(pady=(15, 2))
        tk.Label(self.board_panel, text="Każdy wybór jest losowy i niezależny od poprzednich rund.",
                 bg=FELT, fg=MUTED, font=("Segoe UI", 8)).pack(pady=(0, 10))
        grid = tk.Frame(self.board_panel, bg=FELT)
        grid.pack(padx=13, pady=(0, 14))
        for row in range(5):
            grid.grid_rowconfigure(row, weight=1)
            for col in range(5):
                index = row*5+col
                button = tk.Button(grid, text="?", command=lambda tile=index: self.reveal(tile),
                                   bg="#1b2746", fg="#9bb1dc", activebackground="#283b68",
                                   activeforeground=WHITE, disabledforeground=WHITE,
                                   relief="flat", bd=0, width=5, height=2,
                                   font=("Segoe UI Symbol", 18, "bold"), cursor="hand2")
                button.grid(row=row, column=col, padx=4, pady=4, sticky="nsew")
                self.cell_buttons.append(button)

    def build_controls(self):
        pad = 17
        tk.Label(self.control_panel, text="USTAWIENIA RUNDY", bg=PANEL, fg=CYAN,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=pad, pady=(10, 5))

        bet_row = tk.Frame(self.control_panel, bg=PANEL)
        bet_row.pack(fill="x", padx=pad, pady=(1, 6))
        tk.Label(bet_row, text="STAWKA", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        self.bet_var = tk.StringVar(value=self.bet_setting)
        self.bet_combo = ttk.Combobox(bet_row, textvariable=self.bet_var,
                                      values=BET_PRESETS, width=14, state="normal",
                                      font=("Segoe UI", 10))
        self.bet_combo.pack(side="left", ipady=3)
        tk.Label(bet_row, text="zł", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=7)
        tk.Label(bet_row, text="Wybierz preset albo wpisz własną kwotę.", bg=PANEL, fg="#7084aa",
                 font=("Segoe UI", 8)).pack(anchor="w", pady=(3, 0))

        mine_row = tk.Frame(self.control_panel, bg=PANEL)
        mine_row.pack(fill="x", padx=pad, pady=(0, 3))
        self.mine_value = tk.StringVar(value=str(self.mine_setting))
        line = tk.Frame(mine_row, bg=PANEL)
        line.pack(fill="x")
        tk.Label(line, text="MINY NA PLANSZY", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(side="left")
        self.mine_count_label = tk.Label(line, text="", bg=PANEL, fg=CYAN,
                                         font=("Segoe UI", 11, "bold"))
        self.mine_count_label.pack(side="right")
        self.mine_scale = tk.Scale(mine_row, from_=1, to=24, orient="horizontal",
                                   variable=self.mine_value, command=self._mine_changed,
                                   showvalue=False, resolution=1, bg=PANEL, fg=WHITE,
                                   troughcolor="#293657", highlightthickness=0,
                                   activebackground=CYAN, length=280)
        self.mine_scale.pack(fill="x", pady=(1, 0))
        tk.Label(mine_row, text="1 mina · spokojniej                         24 miny · ryzykowniej",
                 bg=PANEL, fg="#7084aa", font=("Segoe UI", 8)).pack(anchor="w")

        self.auto_var = tk.BooleanVar(value=self.auto_cashout_setting)
        auto_line = tk.Frame(self.control_panel, bg=PANEL)
        auto_line.pack(fill="x", padx=pad, pady=(4, 2))
        self.auto_check = tk.Checkbutton(auto_line, text="Auto cash-out po", variable=self.auto_var,
                                         command=self._auto_changed, bg=PANEL, fg=WHITE,
                                         activebackground=PANEL, activeforeground=WHITE,
                                         selectcolor="#202d4d", font=("Segoe UI", 9))
        self.auto_check.pack(side="left")
        self.auto_target_var = tk.StringVar(value=str(self.auto_target_setting))
        self.auto_spin = tk.Spinbox(auto_line, from_=1, to=24, width=4,
                                    textvariable=self.auto_target_var, bg="#0b1224", fg=WHITE,
                                    buttonbackground="#273557", relief="flat", font=("Segoe UI", 9))
        self.auto_spin.pack(side="left", padx=(5, 3))
        tk.Label(auto_line, text="kryształach", bg=PANEL, fg=SOFT,
                 font=("Segoe UI", 8)).pack(side="left")

        self.sound_var = tk.BooleanVar(value=self.sound_enabled)
        tk.Checkbutton(self.control_panel, text="Efekty dźwiękowe", variable=self.sound_var,
                       command=self._sound_changed, bg=PANEL, fg=SOFT, activebackground=PANEL,
                       activeforeground=WHITE, selectcolor="#202d4d", font=("Segoe UI", 8)).pack(
                           anchor="w", padx=pad, pady=(0, 5))

        self.multiplier_label = tk.Label(self.control_panel, text="×1,0000", bg="#0b1224", fg=CYAN,
                                         font=("Segoe UI", 22, "bold"), padx=11, pady=5)
        self.multiplier_label.pack(fill="x", padx=pad, pady=(3, 1))
        self.payout_label = tk.Label(self.control_panel, text="Możliwa wypłata: —", bg=PANEL, fg=WHITE,
                                     font=("Segoe UI", 10, "bold"))
        self.payout_label.pack(anchor="w", padx=pad, pady=(2, 0))
        self.odds_label = tk.Label(self.control_panel, text="Szansa na następny kryształ: —", bg=PANEL,
                                   fg=SOFT, font=("Segoe UI", 8))
        self.odds_label.pack(anchor="w", padx=pad, pady=(1, 5))
        tk.Label(self.control_panel, text="MNOŻNIK I WYPŁATA ŁĄCZNIE · Z BETEM", bg=PANEL, fg=PURPLE,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=pad, pady=(0, 2))
        self.progression_label = tk.Label(self.control_panel, text="", bg="#0b1224", fg=WHITE,
                                          justify="left", anchor="w", padx=10, pady=5,
                                          font=("Consolas", 8))
        self.progression_label.pack(fill="x", padx=pad, pady=(0, 4))
        self.status_label = tk.Label(self.control_panel, text="Kliknij START albo wybierz dowolne pole.", bg=PANEL,
                                     fg=MUTED, wraplength=300, justify="left",
                                     font=("Segoe UI", 9, "bold"))
        self.status_label.pack(fill="x", padx=pad, pady=(1, 5))
        self.start_button = tk.Button(self.control_panel, text="ROZPOCZNIJ RUNDĘ", command=self.start_round,
                                      bg=GOLD, fg=BG, activebackground="#f3d982", relief="flat",
                                      font=("Segoe UI", 10, "bold"), padx=12, pady=8, cursor="hand2")
        self.start_button.pack(fill="x", padx=pad, pady=(2, 4))
        self.cashout_button = tk.Button(self.control_panel, text="WYBIERZ BEZPIECZNE POLE, ABY WYPŁACIĆ",
                                        command=self.cash_out, bg="#164b48", fg=WHITE,
                                        activebackground=CYAN, activeforeground=BG, relief="flat",
                                        font=("Segoe UI", 9, "bold"), padx=10, pady=6,
                                        cursor="hand2", state="disabled")
        self.cashout_button.pack(fill="x", padx=pad, pady=(0, 5))
        self.forfeit_button = tk.Button(self.control_panel, text="PODDAJ RUNDĘ · STRAĆ STAWKĘ",
                                        command=self.forfeit_round, bg="#2a2033", fg="#e7a5b2",
                                        activebackground="#663347", relief="flat",
                                        font=("Segoe UI", 8, "bold"), padx=10, pady=5,
                                        cursor="hand2", state="disabled")
        self.forfeit_button.pack(fill="x", padx=pad, pady=(0, 3))
        self.stats_label = tk.Label(self.control_panel, text="", bg="#0b1224", fg=MUTED,
                                    justify="left", font=("Segoe UI", 8), padx=10, pady=5)
        self.stats_label.pack(fill="x", padx=pad, pady=(2, 8))

    def _mine_changed(self, value):
        self.mine_setting = max(1, min(24, int(float(value))))
        if hasattr(self, "mine_count_label"):
            self.mine_count_label.config(text=f"{self.mine_setting} min")
        if hasattr(self, "odds_label"):
            self.refresh_controls()
        if self.phase != "playing":
            self._save_game()

    def _auto_changed(self):
        self.auto_cashout_setting = bool(self.auto_var.get())
        try:
            self.auto_target_setting = max(1, min(24, int(self.auto_target_var.get())))
        except ValueError:
            self.auto_target_setting = 3
        self._save_game()

    def _sound_changed(self):
        self.sound_enabled = bool(self.sound_var.get())
        self._save_game()

    def refresh_controls(self):
        self.mine_count_label.config(text=f"{self.mine_setting} min")
        active = self.phase == "playing"
        for control in (self.bet_combo, self.mine_scale, self.auto_check, self.auto_spin):
            control.configure(state="disabled" if active else "normal")
        self.start_button.configure(state="disabled" if active else "normal",
                                    text="RUNDĘ ROZSTRZYGNIĘTO · ZAGRAJ PONOWNIE" if self.phase in ("bust", "cashed") else "ROZPOCZNIJ RUNDĘ")
        self.cashout_button.configure(state="normal" if active and self.revealed else "disabled")
        self.forfeit_button.configure(state="normal" if active else "disabled")
        if self.phase == "betting":
            self.multiplier_label.config(text="×1,0000")
            self.payout_label.config(text="Możliwa wypłata: —")
            self.odds_label.config(text=f"Szansa na pierwszy kryształ: {(25-self.mine_setting)/25:.1%}")
        self._refresh_progression()
        self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")

    @staticmethod
    def _multiplier_text(multiplier: Fraction) -> str:
        value = Decimal(multiplier.numerator)/Decimal(multiplier.denominator)
        return f"×{value.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP):.4f}".replace(".", ",")

    def _refresh_progression(self):
        if not hasattr(self, "progression_label"):
            return
        if self.phase in ("bust", "cashed"):
            self.progression_label.config(text="Runda zakończona. Możesz zmienić ustawienia i zagrać ponownie.")
            return
        mines = self.round_mines if self.phase == "playing" else self.mine_setting
        safe_limit = 25-mines
        first_pick = len(self.revealed)+1 if self.phase == "playing" else 1
        try:
            stake = self.round_stake if self.phase == "playing" else parse_bet(self.bet_var.get())
            if stake <= 0:
                raise ValueError
        except (ValueError, InvalidOperation):
            self.progression_label.config(text="Wpisz prawidłową stawkę, aby zobaczyć wypłaty.")
            return
        if first_pick > safe_limit:
            self.progression_label.config(text="Nie ma już kolejnych bezpiecznych pól.")
            return
        lines = []
        last_pick = min(safe_limit, first_pick+2)
        for picks in range(first_pick, last_pick+1):
            multiplier = multiplier_for(mines, picks)
            payout = payout_cents(stake, multiplier)
            lines.append(f"{picks:02d} kryształ  {self._multiplier_text(multiplier):>8}  →  {self._money(payout)}")
        if last_pick < safe_limit:
            lines.append(f"… kolejne aż do {safe_limit}")
        self.progression_label.config(text="\n".join(lines))

    def start_round(self):
        try:
            bet = parse_bet(self.bet_var.get())
            mine_count = int(self.mine_value.get())
            auto_enabled = bool(self.auto_var.get())
            auto_target = int(self.auto_target_var.get())
            if bet <= 0:
                raise ValueError("Stawka musi być większa od zera.")
            if bet > round(self.bankroll*100):
                raise ValueError("Nie masz wystarczającego salda na tę stawkę.")
            if not 1 <= mine_count <= 24:
                raise ValueError("Wybierz od 1 do 24 min.")
            if auto_enabled and not 1 <= auto_target <= 25-mine_count:
                raise ValueError("Liczba automatycznych kryształów musi mieścić się w bezpiecznych polach.")
        except (ValueError, InvalidOperation) as error:
            messagebox.showerror("Nieprawidłowe ustawienia", str(error), parent=self.root)
            return False

        self.bet_setting = self.bet_var.get()
        self.mine_setting = mine_count
        self.auto_cashout_setting = auto_enabled
        self.auto_target_setting = auto_target
        self.round_mines = mine_count
        self.round_stake = bet
        self.mine_positions = set(random.SystemRandom().sample(range(25), mine_count))
        self.revealed.clear()
        self.phase = "playing"
        self.last_return = 0
        self.last_profit = -bet
        self.multiplier_label.config(text="×1,0000")
        self.payout_label.config(text="Możliwa wypłata: —")
        self.cashout_button.config(text="WYBIERZ BEZPIECZNE POLE, ABY WYPŁACIĆ")
        self.stats["rounds"] += 1
        self.stats["staked"] += bet
        self.casino.bankroll = round(self.bankroll-bet/100, 2)
        self._save_game()
        self._save_wallet()
        self._refresh_stats()
        if self.sound_enabled:
            play_effect("chip")
        self.status_label.config(text=f"Runda aktywna · {mine_count} min · stawka {self._money(bet)}. Wybierz zakryte pole.", fg=WHITE)
        self.render_board()
        self.refresh_controls()
        return True

    def reveal(self, tile: int):
        # The board is intentionally actionable before pressing Start. This
        # makes the first field click start the round and reveal that field.
        if self.phase == "betting" and not self.start_round():
            return
        if self.phase != "playing" or tile in self.revealed:
            return
        self.revealed.add(tile)
        if tile in self.mine_positions:
            self.phase = "bust"
            self.stats["busts"] += 1
            self.last_profit = -self.round_stake
            self.multiplier_label.config(text="×0,0000")
            self.payout_label.config(text="Wypłata: 0,00 zł  ·  stawka utracona")
            self.status_label.config(text=f"MINA! Stawka {self._money(self.round_stake)} została utracona.", fg="#ff8292")
            self.render_board(show_all=True)
            self.refresh_controls()
            self._save_game()
            self._refresh_stats()
            if self.sound_enabled:
                play_effect("ball")
            self._show_toast(f"MINA  ·  −{self._money(self.round_stake)}", "#e85f74")
            return

        if self.sound_enabled:
            play_effect("chip")
        self.render_board()
        picks = len(self.revealed)
        multiplier = multiplier_for(self.round_mines, picks)
        current_return = payout_cents(self.round_stake, multiplier)
        self.last_return = current_return
        self.last_profit = current_return-self.round_stake
        self._set_live_payout(multiplier, current_return)
        safe_total = 25-self.round_mines
        if picks == safe_total:
            self.cash_out(automatic=True)
            return
        if self.auto_cashout_setting and picks >= self.auto_target_setting:
            self.cash_out(automatic=True)
            return
        self.cashout_button.config(text=f"WYJDŹ Z {self._money(current_return)} · ZYSK {self._money(self.last_profit)}", state="normal")
        next_probability = (safe_total-picks)/(25-picks)
        self.odds_label.config(text=f"Szansa na następny kryształ: {next_probability:.1%}  ·  {25-picks} pól pozostało")
        self.status_label.config(text=f"Kryształ znaleziony · {picks} bezpieczne pole{'a' if picks != 1 else ''}.", fg=CYAN)
        self._refresh_progression()

    def _set_live_payout(self, multiplier: Fraction, value: int):
        self.multiplier_label.config(text=self._multiplier_text(multiplier))
        self.payout_label.config(text=f"Możliwa wypłata: {self._money(value)}  ·  zysk {self._money(value-self.round_stake)}")

    def cash_out(self, automatic: bool = False):
        if self.phase != "playing" or not self.revealed:
            return
        multiplier = multiplier_for(self.round_mines, len(self.revealed))
        value = payout_cents(self.round_stake, multiplier)
        self.casino.bankroll = round(self.bankroll+value/100, 2)
        self.last_return = value
        self.last_profit = value-self.round_stake
        self.phase = "cashed"
        self.stats["cashouts"] += 1
        self.stats["returned"] += value
        self._save_game()
        self._save_wallet()
        self.render_board()
        self._set_live_payout(multiplier, value)
        self.refresh_controls()
        self._refresh_stats()
        self.status_label.config(text=("Automatyczna wypłata" if automatic else "Wypłata zabezpieczona")+
                                 f" · otrzymujesz {self._money(value)}.", fg=CYAN)
        if self.sound_enabled:
            play_effect("win")
        self._show_toast(f"WYGRANA  +{self._money(self.last_profit)}", CYAN)

    def forfeit_round(self):
        if self.phase != "playing":
            return
        self.phase = "bust"
        self.stats["busts"] += 1
        self.last_profit = -self.round_stake
        self.multiplier_label.config(text="×0,0000")
        self.payout_label.config(text="Wypłata: 0,00 zł  ·  stawka utracona")
        self.status_label.config(text=f"Runda poddana · utracono {self._money(self.round_stake)}.", fg="#ff8292")
        self.render_board(show_all=True)
        self.refresh_controls()
        self._save_game()
        self._refresh_stats()

    def render_board(self, show_all: bool = False):
        for tile, button in enumerate(self.cell_buttons):
            is_mine = tile in self.mine_positions
            is_revealed = tile in self.revealed
            show_mine = is_mine and (show_all or self.phase == "cashed")
            show_gem = is_revealed and not is_mine
            if show_mine:
                button.configure(text="✥", bg=MINE_BG, fg="#ff8798", state="disabled", cursor="arrow")
            elif show_gem:
                button.configure(text="◆", bg=GEM_BG, fg=CYAN, state="disabled", cursor="arrow")
            elif show_all and not is_mine:
                button.configure(text="◇", bg="#152a3a", fg="#517a91", state="disabled", cursor="arrow")
            elif self.phase in ("betting", "playing"):
                button.configure(text="?", bg="#1b2746", fg="#b9c9ee", state="normal", cursor="hand2")
            else:
                button.configure(text="?", bg="#1b2746", fg="#9bb1dc", state="disabled", cursor="arrow")

    def _refresh_stats(self):
        rounds = self.stats["rounds"]
        net = self.stats["returned"]-self.stats["staked"]
        rtp_text = f"{self.stats['returned']/self.stats['staked']*100:.1f}%" if self.stats["staked"] else "—"
        self.stats_label.config(text=(f"ROZEGRANE RUNDY  {rounds}     WYGRANE  {self.stats['cashouts']}     MINY  {self.stats['busts']}\n"
                                      f"WYNIK SESJI  {self._money(net)}     RTP Z SESJI  {rtp_text}"))

    def _money(self, cents: int) -> str:
        cents = int(cents)
        sign = "−" if cents < 0 else ""
        cents = abs(cents)
        return f"{sign}{cents//100:,}".replace(",", " ")+f",{cents%100:02d} zł"

    def _show_toast(self, text: str, color: str):
        toast = tk.Frame(self.root, bg="#101a32", highlightbackground=color, highlightthickness=2)
        toast.place(relx=.5, rely=.47, anchor="center")
        tk.Label(toast, text=text, bg="#101a32", fg=color, padx=24, pady=15,
                 font=("Segoe UI", 19, "bold")).pack()
        self.root.after(2100, lambda: toast.destroy() if toast.winfo_exists() else None)

    def toggle_fullscreen(self, _event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def exit_fullscreen(self, _event=None):
        self.fullscreen = False
        self.root.attributes("-fullscreen", False)

    def close_app(self):
        if self.phase == "playing":
            messagebox.showinfo("Runda trwa", "Wypłać po bezpiecznym polu albo użyj „Poddaj rundę”, zanim wrócisz do lobby.", parent=self.root)
            return
        self._save_game()
        self.root.destroy()
        self.casino.return_to_lobby()

