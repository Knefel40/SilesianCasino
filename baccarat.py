"""Baccarat (Punto Banco) for Stół 21 · Silesian Casino."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import random
import tkinter as tk
from tkinter import messagebox

from audio_effects import play_effect
from blackjack import GOLD, WHITE, format_amount
from loading_screen import show_loading_screen


BG = "#11090e"
PANEL = "#1a0e16"
FELT = "#3e1320"
FELT_INNER = "#4c1727"
FELT_BORDER = "#8e6c3d"
MUTED = "#c5b2b8"
SOFT_GOLD = "#f3d88e"
PLAYER_COLOR = "#4e9af7"
PLAYER_DARK = "#173252"
BANKER_COLOR = "#e85a68"
BANKER_DARK = "#521a24"
TIE_COLOR = "#48c78e"
TIE_DARK = "#164433"
PAIR_ACCENT = "#d6a85a"

SUITS = [("♠", "#1a1f24"), ("♥", "#c23542"), ("♦", "#c23542"), ("♣", "#1a1f24")]
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
CHIPS = [
    (5, "#d97b54"),
    (10, "#e9e9df"),
    (25, "#60b97c"),
    (50, "#5c8fe0"),
    (100, "#d75b63"),
    (500, "#b087d9"),
]
BET_SPOTS = ("player_pair", "player", "tie", "banker", "banker_pair")
SPOT_LABELS = {
    "player_pair": ("PARA GRACZA", "11:1"),
    "player": ("GRACZ", "1:1"),
    "tie": ("REMIS", "8:1"),
    "banker": ("BANKIER", "0,95:1"),
    "banker_pair": ("PARA BANKIERA", "11:1"),
}
DECK_COUNT = 8
SHOE_SIZE = DECK_COUNT * 52
CUT_CARD_THRESHOLD = 32
HISTORY_LIMIT = 48


def card_points(card: tuple[str, str]) -> int:
    """Return Baccarat point value (0-9) for a single card."""
    rank = card[0]
    if rank == "A":
        return 1
    if rank in ("10", "J", "Q", "K"):
        return 0
    return int(rank)


def hand_total(cards: list[tuple[str, str]]) -> int:
    """Return Baccarat modulo-10 hand score."""
    return sum(card_points(card) for card in cards) % 10


def is_pair(cards: list[tuple[str, str]]) -> bool:
    """Return True if the initial two cards share the same rank."""
    return len(cards) >= 2 and cards[0][0] == cards[1][0]


def banker_should_draw(banker_total: int, player_third_value: int | None) -> bool:
    """Official Punto Banco Banker third-card rule."""
    if player_third_value is None:
        return banker_total <= 5
    if banker_total <= 2:
        return True
    if banker_total == 3:
        return player_third_value != 8
    if banker_total == 4:
        return 2 <= player_third_value <= 7
    if banker_total == 5:
        return 4 <= player_third_value <= 7
    if banker_total == 6:
        return player_third_value in (6, 7)
    return False


def round_half_up_cents(amount: Fraction) -> int:
    """Convert an exact Fraction in grosze to integer grosze using half-up rounding."""
    return (2 * amount.numerator + amount.denominator) // (2 * amount.denominator)


@dataclass
class BaccaratRound:
    player_cards: list[tuple[str, str]]
    banker_cards: list[tuple[str, str]]
    player_total: int
    banker_total: int
    winner: str  # "player", "banker", or "tie"
    natural: bool
    player_pair: bool
    banker_pair: bool
    deal_sequence: list[tuple[str, tuple[str, str], str]]
    spot_returns_cents: dict[str, int]
    total_staked_cents: int
    total_return_cents: int
    net_cents: int
    reshuffled: bool = False


class BaccaratEngine:
    """Pure Punto Banco shoe, drawing logic, and exact grosze settlement."""

    def __init__(self, rng=None):
        self.rng = rng or random.SystemRandom()
        self.shoe: list[tuple[str, str]] = []
        self.new_shoe()

    def new_shoe(self) -> None:
        self.shoe = [
            (rank, suit)
            for _ in range(DECK_COUNT)
            for rank in RANKS
            for suit, _color in SUITS
        ]
        self.rng.shuffle(self.shoe)

    @property
    def cards_remaining(self) -> int:
        return len(self.shoe)

    def draw_card(self) -> tuple[str, str]:
        if not self.shoe:
            self.new_shoe()
        return self.shoe.pop()

    def play_round(self, bets_cents: dict[str, int]) -> BaccaratRound:
        reshuffled = False
        if len(self.shoe) < CUT_CARD_THRESHOLD:
            self.new_shoe()
            reshuffled = True

        p1 = self.draw_card()
        b1 = self.draw_card()
        p2 = self.draw_card()
        b2 = self.draw_card()

        player_cards = [p1, p2]
        banker_cards = [b1, b2]
        deal_sequence: list[tuple[str, tuple[str, str], str]] = [
            ("player", p1, "Rozdanie początkowe…"),
            ("banker", b1, "Rozdanie początkowe…"),
            ("player", p2, "Rozdanie początkowe…"),
            ("banker", b2, "Rozdanie początkowe…"),
        ]

        p_init = hand_total(player_cards)
        b_init = hand_total(banker_cards)
        natural = p_init >= 8 or b_init >= 8

        if not natural:
            player_third_val: int | None = None
            if p_init <= 5:
                p3 = self.draw_card()
                player_cards.append(p3)
                player_third_val = card_points(p3)
                deal_sequence.append(
                    ("player", p3, f"Gracz ma {p_init} — dobiera 3. kartę.")
                )
            if banker_should_draw(b_init, player_third_val):
                b3 = self.draw_card()
                banker_cards.append(b3)
                reason = (
                    f"Bankier ma {b_init} (3. karta Gracza: {player_third_val}) — dobiera."
                    if player_third_val is not None
                    else f"Bankier ma {b_init} — dobiera 3. kartę."
                )
                deal_sequence.append(("banker", b3, reason))

        player_score = hand_total(player_cards)
        banker_score = hand_total(banker_cards)
        if player_score > banker_score:
            winner = "player"
        elif banker_score > player_score:
            winner = "banker"
        else:
            winner = "tie"

        p_pair = is_pair(player_cards)
        b_pair = is_pair(banker_cards)
        spot_returns = self.settle_bets(bets_cents, winner, p_pair, b_pair)
        total_staked = sum(int(bets_cents.get(spot, 0)) for spot in BET_SPOTS)
        total_return = sum(spot_returns.values())

        return BaccaratRound(
            player_cards=player_cards,
            banker_cards=banker_cards,
            player_total=player_score,
            banker_total=banker_score,
            winner=winner,
            natural=natural,
            player_pair=p_pair,
            banker_pair=b_pair,
            deal_sequence=deal_sequence,
            spot_returns_cents=spot_returns,
            total_staked_cents=total_staked,
            total_return_cents=total_return,
            net_cents=total_return - total_staked,
            reshuffled=reshuffled,
        )

    @staticmethod
    def settle_bets(
        bets_cents: dict[str, int],
        winner: str,
        player_pair: bool,
        banker_pair: bool,
    ) -> dict[str, int]:
        """Compute gross returns in grosze for every betting spot."""
        returns: dict[str, int] = {spot: 0 for spot in BET_SPOTS}

        player_bet = int(bets_cents.get("player", 0))
        if player_bet > 0:
            if winner == "player":
                returns["player"] = player_bet * 2
            elif winner == "tie":
                returns["player"] = player_bet

        banker_bet = int(bets_cents.get("banker", 0))
        if banker_bet > 0:
            if winner == "banker":
                # 0.95:1 win => 1.95x gross return (5% commission on profit)
                returns["banker"] = round_half_up_cents(Fraction(banker_bet * 195, 100))
            elif winner == "tie":
                returns["banker"] = banker_bet

        tie_bet = int(bets_cents.get("tie", 0))
        if tie_bet > 0 and winner == "tie":
            returns["tie"] = tie_bet * 9

        player_pair_bet = int(bets_cents.get("player_pair", 0))
        if player_pair_bet > 0 and player_pair:
            returns["player_pair"] = player_pair_bet * 12

        banker_pair_bet = int(bets_cents.get("banker_pair", 0))
        if banker_pair_bet > 0 and banker_pair:
            returns["banker_pair"] = banker_pair_bet * 12

        return returns


class BaccaratApp:
    """Interactive Punto Banco Baccarat table integrated with Stół 21 wallet."""

    def __init__(self, root: tk.Toplevel | tk.Tk, casino=None):
        self.root = root
        self.casino = casino
        self.engine = BaccaratEngine()
        saved = casino.load_game_state("baccarat", {}) if casino else {}
        if not isinstance(saved, dict):
            saved = {}

        raw_history = saved.get("history", [])
        self.history: list[dict] = []
        if isinstance(raw_history, list):
            for entry in raw_history[:HISTORY_LIMIT]:
                if isinstance(entry, dict) and entry.get("winner") in ("player", "banker", "tie"):
                    self.history.append({
                        "winner": entry["winner"],
                        "p": int(entry.get("p", 0)),
                        "b": int(entry.get("b", 0)),
                        "pp": bool(entry.get("pp", False)),
                        "bp": bool(entry.get("bp", False)),
                    })

        raw_stats = saved.get("stats", {}) if isinstance(saved.get("stats", {}), dict) else {}
        self.stats = {
            "rounds": max(0, int(raw_stats.get("rounds", 0))),
            "player_wins": max(0, int(raw_stats.get("player_wins", 0))),
            "banker_wins": max(0, int(raw_stats.get("banker_wins", 0))),
            "ties": max(0, int(raw_stats.get("ties", 0))),
        }
        self.sound_enabled = bool(saved.get("sound_enabled", True))
        self.turbo_enabled = bool(saved.get("turbo_enabled", False))

        self.selected_chip = 25
        self.drag_amount: int | None = None
        self.bets: dict[str, list[int]] = {spot: [] for spot in BET_SPOTS}
        self.bet_order: list[tuple[str, int]] = []
        self.last_bets: dict[str, list[int]] = {}
        self.last_resolved_bets: dict[str, list[int]] = {}
        self.last_spot_returns: dict[str, int] = {}

        self.phase = "betting"  # "betting", "dealing", "finished"
        self.animating = False
        self.pending_round: BaccaratRound | None = None
        self.pending_settled = True
        self.visible_player_cards: list[tuple[str, str]] = []
        self.visible_banker_cards: list[tuple[str, str]] = []
        self.message = "Kliknij lub przeciągnij żetony na wybrane pole zakładu, a potem kliknij ROZDAJ."
        self.spot_rects: dict[str, tuple[float, float, float, float]] = {}
        self.is_fullscreen = False
        self._after_ids: list[str] = []

        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        win_w = min(1180, max(760, screen_w - 60))
        win_h = min(840, max(540, screen_h - 80))
        root.title("Baccarat · Stół 21")
        root.geometry(f"{win_w}x{win_h}")
        root.minsize(min(760, win_w), min(540, win_h))
        root.configure(bg=BG)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        root.protocol("WM_DELETE_WINDOW", self.close_app)

        self.build_ui()
        self.draw()
        self.loading_splash = show_loading_screen(self.root, "baccarat", duration_ms=1450)

    @property
    def bankroll(self) -> float:
        if self.casino:
            return self.casino.bankroll
        return getattr(self, "_local_bankroll", 5000.0)

    @bankroll.setter
    def bankroll(self, value: float) -> None:
        clean = max(0.0, round(float(value), 2))
        if self.casino:
            self.casino.bankroll = clean
        else:
            self._local_bankroll = clean

    @property
    def total_bet(self) -> int:
        return sum(sum(stack) for stack in self.bets.values())

    def _schedule(self, delay_ms: int, callback) -> None:
        after_id = self.root.after(delay_ms, callback)
        self._after_ids.append(after_id)

    def _cancel_scheduled(self) -> None:
        for after_id in self._after_ids:
            try:
                self.root.after_cancel(after_id)
            except tk.TclError:
                pass
        self._after_ids.clear()

    def _play_sfx(self, name: str) -> None:
        if self.sound_enabled:
            play_effect(name)

    def _save_state(self) -> None:
        if not self.casino:
            return
        self.casino.save_game_state(
            "baccarat",
            {
                "history": self.history[:HISTORY_LIMIT],
                "stats": self.stats,
                "sound_enabled": self.sound_enabled,
                "turbo_enabled": self.turbo_enabled,
            },
        )
        self.casino.refresh_wallet()

    def build_ui(self) -> None:
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=22, pady=(14, 10))
        tk.Label(top, text="♛  BACCARAT", bg=BG, fg=WHITE,
                 font=("Segoe UI", 21, "bold")).pack(side="left")
        tk.Label(top, text="PUNTO BANCO   ·   8 TALII", bg=BG, fg=GOLD,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(14, 0), pady=(7, 0))

        self.bank_label = tk.Label(top, text="", bg=BG, fg=GOLD,
                                   font=("Segoe UI", 14, "bold"))
        self.bank_label.pack(side="right", pady=(4, 0))

        if self.casino:
            tk.Button(
                top, text="‹  LOBBY", command=self.close_app,
                bg="#2b1421", fg=WHITE, activebackground=GOLD, activeforeground=BG,
                relief="flat", font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2",
            ).pack(side="right", padx=(0, 10))

        self.fullscreen_button = tk.Button(
            top, text="⛶  PEŁNY EKRAN", command=self.toggle_fullscreen,
            bg="#2b1421", fg=WHITE, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2",
        )
        self.fullscreen_button.pack(side="right", padx=(0, 8))

        tk.Button(
            top, text="?  ZASADY", command=self.show_rules,
            bg="#2b1421", fg=SOFT_GOLD, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=10, pady=7, cursor="hand2",
        ).pack(side="right", padx=(0, 8))

        self.sound_button = tk.Button(
            top, text="", command=self.toggle_sound,
            bg="#2b1421", fg=MUTED, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=9, pady=7, cursor="hand2",
        )
        self.sound_button.pack(side="right", padx=(0, 8))

        self.turbo_button = tk.Button(
            top, text="", command=self.toggle_turbo,
            bg="#2b1421", fg=MUTED, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=9, pady=7, cursor="hand2",
        )
        self.turbo_button.pack(side="right", padx=(0, 8))

        # Main velvet table canvas
        self.table = tk.Canvas(
            self.root, bg=FELT, highlightthickness=1, highlightbackground=FELT_BORDER,
        )
        self.table.pack(fill="both", expand=True, padx=22)
        self.table.bind("<Configure>", lambda _e: self.draw())
        self.table.bind("<Button-1>", self.click_table)
        self.table.bind("<Button-3>", self.right_click_table)

        # Bead Plate roadmap bar
        road_bar = tk.Frame(self.root, bg=PANEL, highlightbackground="#3a1e2e", highlightthickness=1)
        road_bar.pack(fill="x", padx=22, pady=(8, 0))
        road_header = tk.Frame(road_bar, bg=PANEL)
        road_header.pack(side="left", fill="y", padx=(12, 10), pady=6)
        tk.Label(road_header, text="HISTORIA (BEAD PLATE)", bg=PANEL, fg=GOLD,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.road_counts = tk.Label(road_header, text="", bg=PANEL, fg=MUTED,
                                    font=("Segoe UI", 8, "bold"))
        self.road_counts.pack(anchor="w", pady=(2, 0))
        self.shoe_label = tk.Label(road_header, text="", bg=PANEL, fg="#9f8591",
                                   font=("Segoe UI", 7, "bold"))
        self.shoe_label.pack(anchor="w", pady=(2, 0))

        self.road_canvas = tk.Canvas(road_bar, height=62, bg=PANEL, highlightthickness=0)
        self.road_canvas.pack(side="left", fill="x", expand=True, padx=(4, 10), pady=4)
        self.road_canvas.bind("<Configure>", lambda _e: self.draw_roadmap())

        # Bottom controls: chips + action buttons
        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=22, pady=(8, 4))

        chip_frame = tk.Frame(bottom, bg=BG)
        chip_frame.pack(side="left")
        tk.Label(
            chip_frame,
            text="KLIKNIJ LUB PRZECIĄGNIJ ŻETON NA POLE  ·  PRAWY KLIK COFA",
            bg=BG, fg=MUTED, font=("Segoe UI", 7, "bold"),
        ).pack(anchor="w", pady=(0, 2))
        self.chip_canvas = tk.Canvas(chip_frame, width=396, height=48, bg=BG, highlightthickness=0)
        self.chip_canvas.pack(anchor="w")
        self.chip_canvas.bind("<ButtonPress-1>", self.begin_chip_drag)
        self.chip_canvas.bind("<ButtonRelease-1>", self.end_chip_drag)
        self.root.bind("<B1-Motion>", self.move_chip_drag)
        self.root.bind("<ButtonRelease-1>", self.end_chip_drag)

        action_frame = tk.Frame(bottom, bg=BG)
        action_frame.pack(side="right", pady=(6, 0))
        self.buttons: dict[str, tk.Button] = {}
        button_defs = [
            ("undo", "COFNIJ", False),
            ("clear", "WYCZYŚĆ", False),
            ("double_bets", "×2", False),
            ("rebet", "POWTÓRZ", False),
            ("rebet_play", "POWTÓRZ I GRAJ", True),
            ("deal", "ROZDAJ", True),
        ]
        for key, label, primary in button_defs:
            btn = tk.Button(
                action_frame,
                text=label,
                command=lambda k=key: self.handle_action(k),
                bg="#d8b66d" if primary else "#2b1421",
                fg="#1a0c12" if primary else WHITE,
                activebackground=GOLD,
                activeforeground=BG,
                disabledforeground="#6f5a64",
                relief="flat",
                font=("Segoe UI", 9, "bold"),
                padx=11,
                pady=9,
                cursor="hand2",
            )
            btn.pack(side="left", padx=(6, 0))
            self.buttons[key] = btn

        # Footer status
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill="x", padx=24, pady=(2, 10))
        self.status_label = tk.Label(footer, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.status_label.pack(side="left")
        tk.Label(
            footer,
            text="GRACZ 1:1  ·  BANKIER 0,95:1  ·  REMIS 8:1 (ZWROT G/B)  ·  PARY 11:1",
            bg=BG, fg="#8f727e", font=("Segoe UI", 8, "bold"),
        ).pack(side="right")

        self._refresh_toggle_buttons()

    def _refresh_toggle_buttons(self) -> None:
        self.sound_button.configure(
            text="♪  DŹWIĘK: WŁ" if self.sound_enabled else "♪  DŹWIĘK: WYŁ",
            fg=SOFT_GOLD if self.sound_enabled else "#806873",
        )
        self.turbo_button.configure(
            text="⚡ TURBO: WŁ" if self.turbo_enabled else "⚡ TURBO: WYŁ",
            bg="#4d2438" if self.turbo_enabled else "#2b1421",
            fg=SOFT_GOLD if self.turbo_enabled else MUTED,
        )

    def toggle_sound(self) -> None:
        self.sound_enabled = not self.sound_enabled
        self._refresh_toggle_buttons()
        self._save_state()

    def toggle_turbo(self) -> None:
        self.turbo_enabled = not self.turbo_enabled
        self._refresh_toggle_buttons()
        self._save_state()

    def toggle_fullscreen(self, _event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes("-fullscreen", self.is_fullscreen)
        self.fullscreen_button.configure(
            text="⛶  WYJDŹ Z PEŁNEGO EKRANU" if self.is_fullscreen else "⛶  PEŁNY EKRAN"
        )
        return "break"

    def exit_fullscreen(self, _event=None):
        if self.is_fullscreen:
            self.is_fullscreen = False
            self.root.attributes("-fullscreen", False)
            self.fullscreen_button.configure(text="⛶  PEŁNY EKRAN")
            return "break"

    def show_rules(self) -> None:
        messagebox.showinfo(
            "Zasady · Baccarat (Punto Banco)",
            "• Celem jest wytypowanie strony bliższej 9 punktów: Gracz, Bankier lub Remis.\n"
            "• Wartości kart: As = 1, 2–9 = nominał, 10/J/Q/K = 0. Liczy się cyfra jedności (modulo 10).\n"
            "• Natural 8 lub 9 (z pierwszych dwóch kart) kończy rozdanie od razu.\n"
            "• 3. karta Gracza: dobiera przy 0–5, stoi przy 6–7.\n"
            "• 3. karta Bankiera: gdy Gracz stał — dobiera przy 0–5; gdy Gracz dobrał kartę X:\n"
            "  0–2 zawsze dobiera; 3 dobiera oprócz X=8; 4 dobiera dla X∈2..7;\n"
            "  5 dobiera dla X∈4..7; 6 dobiera dla X∈6..7; 7 zawsze stoi.\n\n"
            "WYPŁATY:\n"
            "• Gracz: 1:1  (przy Remisie zwrot stawki)\n"
            "• Bankier: 0,95:1  (5% prowizji od wygranej; przy Remisie zwrot stawki)\n"
            "• Remis: 8:1\n"
            "• Para Gracza / Para Bankiera (dwie pierwsze karty tej samej figury): 11:1",
            parent=self.root,
        )

    def spot_at(self, x: float, y: float) -> str | None:
        for spot, (x1, y1, x2, y2) in self.spot_rects.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return spot
        return None

    def place_chip(self, spot: str, amount: int) -> bool:
        if self.animating:
            return False
        if self.phase == "finished":
            self._reset_for_new_betting()
        if self.bankroll < amount:
            self.message = f"Za mało środków na żeton {amount} zł."
            self.draw()
            return False
        self.bankroll -= amount
        self.bets[spot].append(amount)
        self.bet_order.append((spot, amount))
        self.last_resolved_bets = {}
        self.last_spot_returns = {}
        self._play_sfx("chip")
        label = SPOT_LABELS[spot][0]
        self.message = f"{label}: {sum(self.bets[spot])} zł · Łączna stawka: {self.total_bet} zł."
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()
        self.draw()
        return True

    def _reset_for_new_betting(self) -> None:
        self.phase = "betting"
        self.visible_player_cards = []
        self.visible_banker_cards = []
        self.pending_round = None
        self.last_resolved_bets = {}
        self.last_spot_returns = {}

    def click_table(self, event) -> None:
        if self.animating:
            return
        spot = self.spot_at(event.x, event.y)
        if spot is not None:
            self.place_chip(spot, self.selected_chip)

    def right_click_table(self, event) -> str:
        if self.animating or self.phase != "betting":
            return "break"
        spot = self.spot_at(event.x, event.y)
        if spot is None or not self.bets[spot]:
            return "break"
        amount = self.bets[spot].pop()
        for idx in range(len(self.bet_order) - 1, -1, -1):
            if self.bet_order[idx] == (spot, amount):
                del self.bet_order[idx]
                break
        self.bankroll += amount
        self._play_sfx("chip")
        self.message = f"Cofnięto żeton {amount} zł z pola {SPOT_LABELS[spot][0]}."
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()
        self.draw()
        return "break"

    def begin_chip_drag(self, event) -> None:
        if self.animating:
            return
        idx = max(0, min(len(CHIPS) - 1, int(event.x // 66)))
        self.selected_chip = CHIPS[idx][0]
        self.drag_amount = self.selected_chip
        self.draw_chips()
        self.move_chip_drag(event)

    def move_chip_drag(self, event) -> None:
        if self.drag_amount is None or not self.table.winfo_exists():
            return
        self.table.delete("drag-ghost")
        tx = event.x_root - self.table.winfo_rootx()
        ty = event.y_root - self.table.winfo_rooty()
        if 0 <= tx <= self.table.winfo_width() and 0 <= ty <= self.table.winfo_height():
            color = dict(CHIPS).get(self.drag_amount, GOLD)
            self.table.create_oval(tx - 19, ty - 19, tx + 19, ty + 19,
                                   fill=color, outline=WHITE, width=2, tags="drag-ghost")
            self.table.create_text(tx, ty, text=str(self.drag_amount), fill="#171717",
                                   font=("Segoe UI", 8, "bold"), tags="drag-ghost")

    def end_chip_drag(self, event) -> None:
        if self.drag_amount is None:
            return
        amount = self.drag_amount
        self.drag_amount = None
        if self.table.winfo_exists():
            self.table.delete("drag-ghost")
            tx = event.x_root - self.table.winfo_rootx()
            ty = event.y_root - self.table.winfo_rooty()
            spot = self.spot_at(tx, ty)
            if spot is not None:
                self.place_chip(spot, amount)

    def handle_action(self, key: str) -> None:
        if self.animating:
            return
        if key == "undo" and self.phase == "betting":
            if not self.bet_order:
                return
            spot, amount = self.bet_order.pop()
            if self.bets[spot]:
                self.bets[spot].pop()
            self.bankroll += amount
            self._play_sfx("chip")
            self.message = f"Cofnięto żeton {amount} zł."
            if self.casino:
                self.casino.save_bankroll()
                self.casino.refresh_wallet()
            self.draw()
        elif key == "clear" and self.phase == "betting":
            if self.total_bet <= 0:
                return
            self.bankroll += self.total_bet
            self.bets = {spot: [] for spot in BET_SPOTS}
            self.bet_order.clear()
            self.message = "Zakłady zwrócone do salda."
            if self.casino:
                self.casino.save_bankroll()
                self.casino.refresh_wallet()
            self.draw()
        elif key == "double_bets" and self.phase == "betting":
            needed = self.total_bet
            if needed <= 0:
                return
            if self.bankroll < needed:
                self.message = f"Potrzeba {needed} zł do podwojenia zakładów."
                self.draw()
                return
            self.bankroll -= needed
            for spot in BET_SPOTS:
                extra = list(self.bets[spot])
                self.bets[spot].extend(extra)
                for amount in extra:
                    self.bet_order.append((spot, amount))
            self._play_sfx("chip")
            self.message = f"Podwojono zakłady · Łączna stawka: {self.total_bet} zł."
            if self.casino:
                self.casino.save_bankroll()
                self.casino.refresh_wallet()
            self.draw()
        elif key == "rebet":
            self.apply_rebet(deal_now=False)
        elif key == "rebet_play":
            self.apply_rebet(deal_now=True)
        elif key == "deal":
            self.start_round()

    def apply_rebet(self, *, deal_now: bool) -> None:
        if not self.last_bets:
            return
        needed = sum(sum(stack) for stack in self.last_bets.values())
        if needed <= 0:
            return
        # Refund current bets if still in betting phase before reapplying last layout.
        if self.phase == "betting" and self.total_bet > 0:
            self.bankroll += self.total_bet
            self.bets = {spot: [] for spot in BET_SPOTS}
            self.bet_order.clear()
        if self.bankroll < needed:
            self.message = f"Poprzednie zakłady: {needed} zł · dostępne saldo: {format_amount(self.bankroll)} zł."
            self.draw()
            return
        self._reset_for_new_betting()
        self.bankroll -= needed
        self.bets = {spot: list(self.last_bets.get(spot, [])) for spot in BET_SPOTS}
        self.bet_order = [
            (spot, amount) for spot in BET_SPOTS for amount in self.bets[spot]
        ]
        self._play_sfx("chip")
        self.message = f"Poprzednie zakłady ustawione ({needed} zł)."
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()
        self.draw()
        if deal_now:
            self.start_round()

    def start_round(self) -> None:
        if self.animating:
            return
        if self.phase == "finished":
            self._reset_for_new_betting()
        if self.total_bet <= 0:
            self.message = "Postaw co najmniej jeden zakład przed rozdaniem."
            self.draw()
            return

        bets_cents = {spot: sum(stack) * 100 for spot, stack in self.bets.items()}
        self.last_bets = {spot: list(stack) for spot, stack in self.bets.items()}
        self.last_resolved_bets = {spot: list(stack) for spot, stack in self.bets.items()}
        self.bets = {spot: [] for spot in BET_SPOTS}
        self.bet_order.clear()
        self.last_spot_returns = {}

        round_data = self.engine.play_round(bets_cents)
        self.pending_round = round_data
        self.pending_settled = False
        self.visible_player_cards = []
        self.visible_banker_cards = []
        self.phase = "dealing"
        self.animating = True
        self.message = (
            "Nowy but (8 talii) potasowany · Rozdaję karty…"
            if round_data.reshuffled
            else "Rozdaję karty…"
        )
        self.draw()
        self._animate_sequence(0)

    def _animate_sequence(self, index: int) -> None:
        if not self.pending_round or not self.table.winfo_exists():
            return
        sequence = self.pending_round.deal_sequence
        if index >= len(sequence):
            self._finish_round()
            return

        side, card, status_text = sequence[index]
        self.message = status_text
        self.draw()

        if self.turbo_enabled:
            if side == "player":
                self.visible_player_cards.append(card)
            else:
                self.visible_banker_cards.append(card)
            self._play_sfx("card")
            self.draw()
            self._schedule(75, lambda: self._animate_sequence(index + 1))
            return

        self._fly_card(side, card, lambda: self._schedule(140, lambda: self._animate_sequence(index + 1)))

    def _fly_card(self, side: str, card: tuple[str, str], on_land) -> None:
        c = self.table
        w, h = c.winfo_width(), c.winfo_height()
        if w < 100 or h < 100:
            if side == "player":
                self.visible_player_cards.append(card)
            else:
                self.visible_banker_cards.append(card)
            self.draw()
            on_land()
            return

        cards = self.visible_player_cards if side == "player" else self.visible_banker_cards
        target_x, target_y = self._card_slot_position(side, len(cards), w, h)
        start_x, start_y = w - 64, 42
        self._play_sfx("card")
        self._draw_card(start_x, start_y, card, tags=("fly",))
        steps = 10

        def step(frame: int = 0) -> None:
            if not c.winfo_exists():
                return
            if frame >= steps:
                c.delete("fly")
                cards.append(card)
                self.draw()
                on_land()
                return
            c.move("fly", (target_x - start_x) / steps, (target_y - start_y) / steps)
            self._schedule(15, lambda: step(frame + 1))

        step()

    def _apply_pending_settlement(self) -> None:
        if self.pending_settled or not self.pending_round:
            return
        rnd = self.pending_round
        self.pending_settled = True
        self.bankroll += round(rnd.total_return_cents / 100.0, 2)
        self.last_spot_returns = dict(rnd.spot_returns_cents)

        self.stats["rounds"] += 1
        if rnd.winner == "player":
            self.stats["player_wins"] += 1
        elif rnd.winner == "banker":
            self.stats["banker_wins"] += 1
        else:
            self.stats["ties"] += 1

        self.history.insert(
            0,
            {
                "winner": rnd.winner,
                "p": rnd.player_total,
                "b": rnd.banker_total,
                "pp": rnd.player_pair,
                "bp": rnd.banker_pair,
            },
        )
        self.history = self.history[:HISTORY_LIMIT]
        self._save_state()
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()

    def _finish_round(self) -> None:
        if not self.pending_round:
            return
        rnd = self.pending_round
        self._apply_pending_settlement()
        self.animating = False
        self.phase = "finished"

        winner_text = {
            "player": f"WYGRYWA GRACZ ({rnd.player_total} vs {rnd.banker_total})",
            "banker": f"WYGRYWA BANKIER ({rnd.banker_total} vs {rnd.player_total})",
            "tie": f"REMIS ({rnd.player_total} : {rnd.banker_total})",
        }[rnd.winner]
        if rnd.natural:
            winner_text = f"NATURAL · {winner_text}"
        extras = []
        if rnd.player_pair:
            extras.append("PARA GRACZA")
        if rnd.banker_pair:
            extras.append("PARA BANKIERA")
        if extras:
            winner_text += " · " + " & ".join(extras)

        ret_zl = rnd.total_return_cents / 100.0
        net_zl = rnd.net_cents / 100.0
        if rnd.net_cents > 0:
            self.message = f"{winner_text}   |   Zwrot: {format_amount(ret_zl)} zł (+{format_amount(net_zl)} zł)"
        elif rnd.net_cents == 0 and rnd.total_return_cents > 0:
            self.message = f"{winner_text}   |   Zwrot stawki: {format_amount(ret_zl)} zł"
        else:
            self.message = f"{winner_text}   |   Zwrot: {format_amount(ret_zl)} zł"

        self.draw()
        if rnd.net_cents > 0:
            self._play_sfx("win")
            self.show_win_banner(net_zl)

    @staticmethod
    def _card_slot_position(side: str, index: int, width: float, height: float) -> tuple[float, float]:
        center_x = width * (0.28 if side == "player" else 0.72)
        card_w = 56
        gap = 12
        total_w = 3 * card_w + 2 * gap
        start_x = center_x - total_w / 2
        y = max(56.0, height * 0.14)
        return start_x + index * (card_w + gap), y

    def _draw_card(
        self,
        x: float,
        y: float,
        card: tuple[str, str],
        highlight: bool = False,
        third_card: bool = False,
        tags: tuple[str, ...] = ("ui",),
    ) -> None:
        w, h = 56, 78
        rank, suit = card
        color = next(col for s, col in SUITS if s == suit)
        self.table.create_rectangle(x + 3, y + 4, x + w + 3, y + h + 4,
                                    fill="#200810", outline="", tags=tags)
        outline = SOFT_GOLD if highlight else "#e2d4c2"
        self.table.create_rectangle(x, y, x + w, y + h, fill=WHITE,
                                    outline=outline, width=2 if highlight else 1, tags=tags)
        self.table.create_text(x + 7, y + 7, text=rank, fill=color,
                               font=("Segoe UI", 10, "bold"), anchor="nw", tags=tags)
        self.table.create_text(x + 8, y + 23, text=suit, fill=color,
                               font=("Segoe UI Symbol", 9), anchor="nw", tags=tags)
        self.table.create_text(x + w / 2, y + h / 2 + 4, text=suit, fill=color,
                               font=("Segoe UI Symbol", 23), tags=tags)
        if third_card:
            self.table.create_text(x + w / 2, y + h + 11, text="3. KARTA", fill=SOFT_GOLD,
                                   font=("Segoe UI", 7, "bold"), tags=tags)

    def draw(self) -> None:
        if not hasattr(self, "table") or not self.table.winfo_exists():
            return
        c = self.table
        c.delete("ui")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 100 or h < 100:
            self._refresh_chrome()
            return

        # Decorative VIP velvet arc & subtle table frame
        c.create_rectangle(10, 10, w - 10, h - 10, fill=FELT_INNER, outline="#6f4e2d", width=1, tags="ui")
        c.create_oval(w * 0.10, -h * 0.50, w * 0.90, h * 0.40, outline="#765532", width=2, tags="ui")
        c.create_line(w / 2, 24, w / 2, max(160, h * 0.42), fill="#652939", width=1, dash=(4, 4), tags="ui")

        winner = self.pending_round.winner if (self.phase == "finished" and self.pending_round) else None

        # Top card areas: PLAYER (left) vs BANKER (right)
        for side, title, accent, cx in (
            ("player", "GRACZ · PUNTO", PLAYER_COLOR, w * 0.28),
            ("banker", "BANKIER · BANCO", BANKER_COLOR, w * 0.72),
        ):
            cards = self.visible_player_cards if side == "player" else self.visible_banker_cards
            is_winner = winner == side
            c.create_text(cx, 32, text=title, fill=SOFT_GOLD if is_winner else accent,
                          font=("Segoe UI", 11, "bold"), tags="ui")
            # Empty card outlines for 2 base cards (+ optional 3rd)
            for slot_idx in range(3):
                sx, sy = self._card_slot_position(side, slot_idx, w, h)
                dash = (3, 3) if slot_idx == 2 else ()
                c.create_rectangle(
                    sx, sy, sx + 56, sy + 78,
                    outline="#764252" if slot_idx < 2 else "#5c2a3a",
                    width=1, dash=dash, tags="ui",
                )
            for idx, card in enumerate(cards):
                sx, sy = self._card_slot_position(side, idx, w, h)
                self._draw_card(sx, sy, card, highlight=is_winner, third_card=(idx == 2))

            score_y = max(56.0, h * 0.14) + 104
            if cards:
                score = hand_total(cards)
                badge_bg = PLAYER_DARK if side == "player" else BANKER_DARK
                c.create_oval(cx - 21, score_y - 17, cx + 21, score_y + 17,
                              fill=badge_bg, outline=SOFT_GOLD if is_winner else accent, width=2, tags="ui")
                c.create_text(cx, score_y, text=str(score), fill=WHITE,
                              font=("Segoe UI", 14, "bold"), tags="ui")
                if self.phase == "finished" and self.pending_round and self.pending_round.natural and score >= 8:
                    c.create_text(cx + 30, score_y, text="NATURAL", fill=SOFT_GOLD,
                                  font=("Segoe UI", 8, "bold"), anchor="w", tags="ui")
            else:
                c.create_text(cx, score_y, text="—", fill="#8a5f6c",
                              font=("Segoe UI", 12, "bold"), tags="ui")

        # VS / Result badge in center
        center_badge_y = max(56.0, h * 0.14) + 42
        c.create_oval(w / 2 - 22, center_badge_y - 22, w / 2 + 22, center_badge_y + 22,
                      fill="#290d16", outline=GOLD, width=2, tags="ui")
        vs_text = (
            "G" if winner == "player" else "B" if winner == "banker" else "R" if winner == "tie" else "VS"
        )
        vs_color = (
            PLAYER_COLOR if winner == "player" else BANKER_COLOR if winner == "banker" else TIE_COLOR if winner == "tie" else SOFT_GOLD
        )
        c.create_text(w / 2, center_badge_y, text=vs_text, fill=vs_color,
                      font=("Segoe UI", 11, "bold"), tags="ui")

        # Betting zones layout
        self.spot_rects = {}
        zone_top = max(206.0, h * 0.49)
        zone_bottom = max(zone_top + 112.0, h - 46.0)
        zone_h = zone_bottom - zone_top
        pad_x = max(22.0, w * 0.04)
        usable_w = w - 2 * pad_x
        gap = 10.0

        # Top row of betting table: TIE (center), PLAYER PAIR (left), BANKER PAIR (right)
        side_row_h = max(48.0, zone_h * 0.40)
        main_row_top = zone_top + side_row_h + 10.0
        col3_w = (usable_w - 2 * gap) / 3.0

        zones = [
            ("player_pair", pad_x, zone_top, pad_x + col3_w, zone_top + side_row_h, "#2b1c2d", PAIR_ACCENT),
            ("tie", pad_x + col3_w + gap, zone_top, pad_x + 2 * col3_w + gap, zone_top + side_row_h, TIE_DARK, TIE_COLOR),
            ("banker_pair", pad_x + 2 * (col3_w + gap), zone_top, pad_x + usable_w, zone_top + side_row_h, "#2b1c2d", PAIR_ACCENT),
            ("player", pad_x, main_row_top, pad_x + (usable_w - gap) / 2.0, zone_bottom, PLAYER_DARK, PLAYER_COLOR),
            ("banker", pad_x + (usable_w + gap) / 2.0, main_row_top, pad_x + usable_w, zone_bottom, BANKER_DARK, BANKER_COLOR),
        ]

        visible_bets = self.bets if self.total_bet > 0 else self.last_resolved_bets
        for spot, x1, y1, x2, y2, fill, accent in zones:
            self.spot_rects[spot] = (x1, y1, x2, y2)
            won_cents = self.last_spot_returns.get(spot, 0) if self.phase == "finished" else 0
            staked_here = sum(visible_bets.get(spot, []))
            is_winning_spot = (
                self.phase == "finished"
                and self.pending_round is not None
                and (
                    (spot == self.pending_round.winner)
                    or (spot == "player_pair" and self.pending_round.player_pair)
                    or (spot == "banker_pair" and self.pending_round.banker_pair)
                )
            )
            outline = SOFT_GOLD if is_winning_spot else accent if staked_here else "#7c5261"
            width_px = 3 if is_winning_spot else 2 if staked_here else 1
            c.create_rectangle(x1, y1, x2, y2, fill=fill, outline=outline, width=width_px, tags="ui")

            title, odds = SPOT_LABELS[spot]
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            c.create_text(cx, y1 + 16, text=f"{title}  ·  {odds}",
                          fill=SOFT_GOLD if is_winning_spot else WHITE,
                          font=("Segoe UI", 9 if spot in ("player", "banker") else 8, "bold"),
                          tags="ui")

            if staked_here > 0:
                chips = visible_bets[spot]
                chip_cx = cx - 42 if (x2 - x1) > 180 else x1 + 26
                chip_cy = cy + 9
                for idx, val in enumerate(chips[-4:]):
                    yy = chip_cy - idx * 3
                    c.create_oval(chip_cx - 13, yy - 9, chip_cx + 13, yy + 9,
                                  fill=dict(CHIPS).get(val, GOLD), outline=WHITE, width=1, tags="ui")
                if self.phase == "finished" and won_cents > 0:
                    badge_txt = f"ZWROT {format_amount(won_cents / 100.0)} zł"
                    badge_col = "#9bf0bd"
                else:
                    badge_txt = f"{staked_here} zł"
                    badge_col = SOFT_GOLD
                c.create_text(cx + (12 if (x2 - x1) > 180 else 10), cy + 10,
                              text=badge_txt, fill=badge_col,
                              font=("Segoe UI", 11 if spot in ("player", "banker") else 9, "bold"),
                              tags="ui")
            else:
                c.create_text(cx, cy + 10, text="POSTAW", fill="#987d87",
                              font=("Segoe UI", 8, "bold"), tags="ui")

        # Bottom message on felt
        c.create_text(w / 2, h - 18, text=self.message, fill=WHITE,
                      font=("Segoe UI", 9, "bold"), tags="ui")

        self._refresh_chrome()

    def _refresh_chrome(self) -> None:
        self.bank_label.configure(text=f"BUDŻET  {format_amount(self.bankroll)}  zł")
        shown_bet = self.total_bet if self.phase == "betting" else (
            self.pending_round.total_staked_cents / 100.0 if self.pending_round else 0
        )
        self.status_label.configure(
            text=(
                f"Rozdania: {self.stats['rounds']}   ·   "
                f"Gracz: {self.stats['player_wins']}   "
                f"Bankier: {self.stats['banker_wins']}   "
                f"Remis: {self.stats['ties']}   ·   "
                f"Stawka: {format_amount(shown_bet)} zł"
            )
        )
        self.road_counts.configure(
            text=f"G: {self.stats['player_wins']}  ·  B: {self.stats['banker_wins']}  ·  R: {self.stats['ties']}"
        )
        self.shoe_label.configure(text=f"But: {self.engine.cards_remaining}/{SHOE_SIZE} kart")
        self.draw_chips()
        self.draw_roadmap()

        in_bet = self.phase == "betting" and not self.animating
        can_start = not self.animating and self.total_bet > 0
        last_total = sum(sum(stack) for stack in self.last_bets.values())
        can_rebet = (
            not self.animating
            and last_total > 0
            and (self.bankroll + (self.total_bet if in_bet else 0)) >= last_total
        )

        self.buttons["undo"].configure(state="normal" if in_bet and bool(self.bet_order) else "disabled")
        self.buttons["clear"].configure(state="normal" if in_bet and self.total_bet > 0 else "disabled")
        self.buttons["double_bets"].configure(
            state="normal" if in_bet and self.total_bet > 0 and self.bankroll >= self.total_bet else "disabled"
        )
        self.buttons["rebet"].configure(state="normal" if can_rebet else "disabled")
        self.buttons["rebet_play"].configure(state="normal" if can_rebet else "disabled")
        self.buttons["deal"].configure(state="normal" if can_start else "disabled")

    def draw_chips(self) -> None:
        if not hasattr(self, "chip_canvas") or not self.chip_canvas.winfo_exists():
            return
        self.chip_canvas.delete("all")
        for idx, (amount, color) in enumerate(CHIPS):
            x = 33 + idx * 66
            disabled = self.animating or self.bankroll < amount
            fill = "#4c3b43" if disabled else color
            selected = amount == self.selected_chip
            self.chip_canvas.create_oval(
                x - 20, 4, x + 20, 44,
                fill=fill, outline=SOFT_GOLD if selected else WHITE,
                width=3 if selected else 1,
            )
            self.chip_canvas.create_text(
                x, 24, text=str(amount), fill="#171717", font=("Segoe UI", 8, "bold")
            )

    def draw_roadmap(self) -> None:
        if not hasattr(self, "road_canvas") or not self.road_canvas.winfo_exists():
            return
        c = self.road_canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 60:
            return
        if not self.history:
            c.create_text(w / 2, h / 2, text="Historia rozdań pojawi się po pierwszej partii",
                          fill="#8d727e", font=("Segoe UI", 8))
            return

        rows = 2
        cell = 26
        max_cols = max(1, int((w - 8) // cell))
        visible = list(reversed(self.history[: max_cols * rows]))
        for idx, item in enumerate(visible):
            col, row = divmod(idx, rows)
            cx = 16 + col * cell
            cy = 17 + row * cell
            winner = item["winner"]
            fill = PLAYER_COLOR if winner == "player" else BANKER_COLOR if winner == "banker" else TIE_COLOR
            letter = "G" if winner == "player" else "B" if winner == "banker" else "R"
            newest = idx == len(visible) - 1
            c.create_oval(
                cx - 10, cy - 10, cx + 10, cy + 10,
                fill=fill, outline=SOFT_GOLD if newest else WHITE, width=2 if newest else 1,
            )
            c.create_text(cx, cy, text=letter, fill=WHITE, font=("Segoe UI", 8, "bold"))
            if item.get("pp"):
                c.create_oval(cx - 11, cy - 11, cx - 5, cy - 5, fill=PLAYER_COLOR, outline=WHITE, width=1)
            if item.get("bp"):
                c.create_oval(cx + 5, cy + 5, cx + 11, cy + 11, fill=BANKER_COLOR, outline=WHITE, width=1)

    def show_win_banner(self, net_amount: float) -> None:
        c = self.table
        c.delete("win-banner")
        w, h = c.winfo_width(), c.winfo_height()
        x, y = w / 2, h * 0.42
        label = f"WYGRANA  +{format_amount(net_amount)} zł"
        c.create_rectangle(x - 185, y - 28, x + 185, y + 28,
                           fill="#1f0a12", outline=SOFT_GOLD, width=2, tags="win-banner")
        title = c.create_text(x, y, text=label, fill=SOFT_GOLD,
                              font=("Segoe UI", 18, "bold"), tags="win-banner")

        def animate(frame: int = 0) -> None:
            if frame >= 20 or not c.winfo_exists():
                if c.winfo_exists():
                    c.delete("win-banner")
                return
            if frame < 7:
                c.move("win-banner", 0, -1.2)
                c.itemconfigure(title, font=("Segoe UI", 18 + frame, "bold"))
            elif frame > 13:
                fade = ("#d7be7a", "#ad9362", "#83694e", "#5b423c", "#392228", "#1f0a12")
                c.itemconfigure(title, fill=fade[min(frame - 14, len(fade) - 1)])
            self._schedule(80, lambda: animate(frame + 1))

        animate()

    def close_app(self) -> None:
        self._cancel_scheduled()
        # Refund unplayed chips on the table if closing during betting.
        if self.phase == "betting" and self.total_bet > 0:
            self.bankroll += self.total_bet
            self.bets = {spot: [] for spot in BET_SPOTS}
            self.bet_order.clear()
        elif not self.pending_settled and self.pending_round is not None:
            # Ensure a round already dealt is settled cleanly before exit.
            self._apply_pending_settlement()
        if self.casino:
            self.casino.save_bankroll()
        self._save_state()
        try:
            self.root.destroy()
        finally:
            if self.casino:
                self.casino.return_to_lobby()


if __name__ == "__main__":
    from casino import CasinoApp

    app_root = tk.Tk()
    CasinoApp(app_root)
    app_root.mainloop()
