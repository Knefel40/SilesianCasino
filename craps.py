"""Casino Craps with physics-style dice roll animations for Stół 21 · Silesian Casino."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
import random
import tkinter as tk
from tkinter import messagebox

from audio_effects import play_effect
from blackjack import GOLD, WHITE, format_amount
from loading_screen import show_loading_screen


BG = "#071814"
PANEL = "#0c251f"
FELT = "#0d4a37"
FELT_DARK = "#0a392a"
FELT_BORDER = "#b9934d"
LINE_GOLD = "#d9bc79"
MUTED = "#a3c0b5"
SOFT_GOLD = "#f5dc93"
DICE_RED = "#c92434"
DICE_DARK = "#851220"
DICE_SHINE = "#f06b79"
WIN_GREEN = "#5ee09b"
LOSE_RED = "#eb6e78"
PUCK_OFF_BG = "#161b1e"
PUCK_ON_BG = "#f8f3e3"

CHIPS = [
    (5, "#d97b54"),
    (10, "#e9e9df"),
    (25, "#60b97c"),
    (50, "#5c8fe0"),
    (100, "#d75b63"),
    (500, "#b087d9"),
]

POINT_NUMBERS = (4, 5, 6, 8, 9, 10)
PLACE_SPOTS = ("place_4", "place_5", "place_6", "place_8", "place_9", "place_10")
HARD_SPOTS = ("hard_4", "hard_6", "hard_8", "hard_10")
ALL_SPOTS = (
    "pass",
    "pass_odds",
    "dont_pass",
    "dont_pass_odds",
    *PLACE_SPOTS,
    "field",
    "any_7",
    "any_craps",
    *HARD_SPOTS,
)
CONTRACT_SPOTS = ("pass", "dont_pass")

SPOT_META = {
    "pass": ("PASS LINE", "1:1"),
    "pass_odds": ("PASS ODDS", "TRUE"),
    "dont_pass": ("DON’T PASS", "1:1 · BAR 12"),
    "dont_pass_odds": ("LAY ODDS", "TRUE"),
    "place_4": ("PLACE 4", "9:5"),
    "place_5": ("PLACE 5", "7:5"),
    "place_6": ("PLACE 6", "7:6"),
    "place_8": ("PLACE 8", "7:6"),
    "place_9": ("PLACE 9", "7:5"),
    "place_10": ("PLACE 10", "9:5"),
    "field": ("FIELD (2×2 · 3×12)", "1:1 / 2:1 / 3:1"),
    "any_7": ("ANY 7", "4:1"),
    "any_craps": ("ANY CRAPS (2·3·12)", "7:1"),
    "hard_4": ("HARD 4 (2+2)", "7:1"),
    "hard_6": ("HARD 6 (3+3)", "9:1"),
    "hard_8": ("HARD 8 (4+4)", "9:1"),
    "hard_10": ("HARD 10 (5+5)", "7:1"),
}

PLACE_PROFIT_RATIOS = {
    "place_4": Fraction(9, 5),
    "place_5": Fraction(7, 5),
    "place_6": Fraction(7, 6),
    "place_8": Fraction(7, 6),
    "place_9": Fraction(7, 5),
    "place_10": Fraction(9, 5),
}

PASS_ODDS_RATIOS = {
    4: Fraction(2, 1),
    5: Fraction(3, 2),
    6: Fraction(6, 5),
    8: Fraction(6, 5),
    9: Fraction(3, 2),
    10: Fraction(2, 1),
}

DONT_PASS_ODDS_RATIOS = {
    4: Fraction(1, 2),
    5: Fraction(2, 3),
    6: Fraction(5, 6),
    8: Fraction(5, 6),
    9: Fraction(2, 3),
    10: Fraction(1, 2),
}

HARD_META = {
    "hard_4": (4, Fraction(7, 1)),
    "hard_6": (6, Fraction(9, 1)),
    "hard_8": (8, Fraction(9, 1)),
    "hard_10": (10, Fraction(7, 1)),
}

FIELD_NUMBERS = {2, 3, 4, 9, 10, 11, 12}
HISTORY_LIMIT = 24

PIP_COORDS = {
    1: ((0.0, 0.0),),
    2: ((-0.26, -0.26), (0.26, 0.26)),
    3: ((-0.26, -0.26), (0.0, 0.0), (0.26, 0.26)),
    4: ((-0.26, -0.26), (0.26, -0.26), (-0.26, 0.26), (0.26, 0.26)),
    5: ((-0.26, -0.26), (0.26, -0.26), (0.0, 0.0), (-0.26, 0.26), (0.26, 0.26)),
    6: ((-0.26, -0.28), (0.26, -0.28), (-0.26, 0.0), (0.26, 0.0), (-0.26, 0.28), (0.26, 0.28)),
}


def round_half_up_cents(amount: Fraction) -> int:
    """Round an exact Fraction in grosze to integer grosze (half-up)."""
    return (2 * amount.numerator + amount.denominator) // (2 * amount.denominator)


def roll_callout(d1: int, d2: int, phase_event: str) -> str:
    total = d1 + d2
    hard = d1 == d2
    if phase_event == "seven_out":
        return "SEVEN OUT · 7"
    if phase_event == "natural":
        return "NATURAL 7!" if total == 7 else "YO-LEVEN · 11!"
    if phase_event == "point_hit":
        return f"PUNKT TRAFIONY · {'HARD ' if hard else ''}{total}!"
    if phase_event == "point_set":
        return f"PUNKT USTALONY · {total}"
    names = {
        2: "SNAKE EYES · 2",
        3: "ACE DEUCE · 3",
        4: "HARD 4 (2+2)" if hard else "EASY 4",
        5: "FEVER FIVE · 5",
        6: "HARD 6 (3+3)" if hard else "EASY 6",
        7: "SEVEN · 7",
        8: "HARD 8 (4+4)" if hard else "EASY 8",
        9: "NINA · 9",
        10: "HARD 10 (5+5)" if hard else "EASY 10",
        11: "YO-LEVEN · 11",
        12: "BOXCARS · 12",
    }
    return names[total]


@dataclass
class CrapsRollResult:
    d1: int
    d2: int
    total: int
    prev_point: int | None
    new_point: int | None
    phase_event: str
    callout: str
    payouts_cents: dict[str, int]
    remaining_bets_cents: dict[str, int]
    outcomes: dict[str, str]  # "win", "push", "lose", "stay", "off"
    total_payout_cents: int
    total_removed_cents: int
    net_profit_cents: int


class CrapsEngine:
    """Authentic Las Vegas Craps engine with exact grosze accounting."""

    def __init__(self, rng=None):
        self.rng = rng or random.SystemRandom()
        self.point: int | None = None

    def roll_dice(self) -> tuple[int, int]:
        return self.rng.randint(1, 6), self.rng.randint(1, 6)

    def resolve_roll(
        self,
        bets_cents: dict[str, int],
        d1: int | None = None,
        d2: int | None = None,
    ) -> CrapsRollResult:
        if d1 is None or d2 is None:
            d1, d2 = self.roll_dice()
        total = d1 + d2
        is_hard = d1 == d2
        prev_point = self.point

        payouts: dict[str, int] = {spot: 0 for spot in ALL_SPOTS}
        remaining: dict[str, int] = {spot: int(bets_cents.get(spot, 0)) for spot in ALL_SPOTS}
        outcomes: dict[str, str] = {}
        removed_total = 0

        # 1. Determine phase transition (Come-Out vs Point)
        if prev_point is None:
            if total in (7, 11):
                phase_event = "natural"
                new_point = None
            elif total in (2, 3, 12):
                phase_event = "craps"
                new_point = None
            else:
                phase_event = "point_set"
                new_point = total
        else:
            if total == prev_point:
                phase_event = "point_hit"
                new_point = None
            elif total == 7:
                phase_event = "seven_out"
                new_point = None
            else:
                phase_event = "continue"
                new_point = prev_point

        # 2. Pass Line & Pass Odds
        pass_bet = remaining["pass"]
        pass_odds = remaining["pass_odds"]
        if pass_bet > 0:
            if phase_event in ("natural", "point_hit"):
                payouts["pass"] = pass_bet * 2
                remaining["pass"] = 0
                removed_total += pass_bet
                outcomes["pass"] = "win"
            elif phase_event in ("craps", "seven_out"):
                remaining["pass"] = 0
                removed_total += pass_bet
                outcomes["pass"] = "lose"
            else:
                outcomes["pass"] = "stay"

        if pass_odds > 0:
            if phase_event == "point_hit" and prev_point is not None:
                profit = round_half_up_cents(Fraction(pass_odds) * PASS_ODDS_RATIOS[prev_point])
                payouts["pass_odds"] = pass_odds + profit
                remaining["pass_odds"] = 0
                removed_total += pass_odds
                outcomes["pass_odds"] = "win"
            elif phase_event == "seven_out":
                remaining["pass_odds"] = 0
                removed_total += pass_odds
                outcomes["pass_odds"] = "lose"
            else:
                outcomes["pass_odds"] = "stay"

        # 3. Don't Pass & Don't Pass Odds (Bar 12 push on Come-Out 12)
        dp_bet = remaining["dont_pass"]
        dp_odds = remaining["dont_pass_odds"]
        if dp_bet > 0:
            if prev_point is None:
                if total in (2, 3):
                    payouts["dont_pass"] = dp_bet * 2
                    remaining["dont_pass"] = 0
                    removed_total += dp_bet
                    outcomes["dont_pass"] = "win"
                elif total == 12:
                    payouts["dont_pass"] = dp_bet
                    remaining["dont_pass"] = 0
                    removed_total += dp_bet
                    outcomes["dont_pass"] = "push"
                elif total in (7, 11):
                    remaining["dont_pass"] = 0
                    removed_total += dp_bet
                    outcomes["dont_pass"] = "lose"
                else:
                    outcomes["dont_pass"] = "stay"
            else:
                if phase_event == "seven_out":
                    payouts["dont_pass"] = dp_bet * 2
                    remaining["dont_pass"] = 0
                    removed_total += dp_bet
                    outcomes["dont_pass"] = "win"
                elif phase_event == "point_hit":
                    remaining["dont_pass"] = 0
                    removed_total += dp_bet
                    outcomes["dont_pass"] = "lose"
                else:
                    outcomes["dont_pass"] = "stay"

        if dp_odds > 0:
            if phase_event == "seven_out" and prev_point is not None:
                profit = round_half_up_cents(Fraction(dp_odds) * DONT_PASS_ODDS_RATIOS[prev_point])
                payouts["dont_pass_odds"] = dp_odds + profit
                remaining["dont_pass_odds"] = 0
                removed_total += dp_odds
                outcomes["dont_pass_odds"] = "win"
            elif phase_event == "point_hit":
                remaining["dont_pass_odds"] = 0
                removed_total += dp_odds
                outcomes["dont_pass_odds"] = "lose"
            else:
                outcomes["dont_pass_odds"] = "stay"

        # 4. Place Bets (working when Point is ON; OFF on Come-Out roll)
        for spot in PLACE_SPOTS:
            stake = remaining[spot]
            if stake <= 0:
                continue
            target_num = int(spot.split("_")[1])
            if prev_point is None:
                outcomes[spot] = "off"
                continue
            if total == target_num:
                # Classic Vegas Place Bet: pays profit to bankroll, stake stays active
                payouts[spot] = round_half_up_cents(Fraction(stake) * PLACE_PROFIT_RATIOS[spot])
                outcomes[spot] = "win"
            elif total == 7:
                remaining[spot] = 0
                removed_total += stake
                outcomes[spot] = "lose"
            else:
                outcomes[spot] = "stay"

        # 5. Hardways (working when Point is ON; OFF on Come-Out roll)
        for spot, (target_num, ratio) in HARD_META.items():
            stake = remaining[spot]
            if stake <= 0:
                continue
            if prev_point is None:
                outcomes[spot] = "off"
                continue
            if total == target_num and is_hard:
                # Pays profit and keeps bet riding on the table
                payouts[spot] = round_half_up_cents(Fraction(stake) * ratio)
                outcomes[spot] = "win"
            elif total == 7 or (total == target_num and not is_hard):
                remaining[spot] = 0
                removed_total += stake
                outcomes[spot] = "lose"
            else:
                outcomes[spot] = "stay"

        # 6. One-roll bets (ALWAYS working: Field, Any 7, Any Craps)
        field_bet = remaining["field"]
        if field_bet > 0:
            remaining["field"] = 0
            removed_total += field_bet
            if total in FIELD_NUMBERS:
                mult = 4 if total == 12 else 3 if total == 2 else 2
                payouts["field"] = field_bet * mult
                outcomes["field"] = "win"
            else:
                outcomes["field"] = "lose"

        any7_bet = remaining["any_7"]
        if any7_bet > 0:
            remaining["any_7"] = 0
            removed_total += any7_bet
            if total == 7:
                payouts["any_7"] = any7_bet * 5
                outcomes["any_7"] = "win"
            else:
                outcomes["any_7"] = "lose"

        craps_bet = remaining["any_craps"]
        if craps_bet > 0:
            remaining["any_craps"] = 0
            removed_total += craps_bet
            if total in (2, 3, 12):
                payouts["any_craps"] = craps_bet * 8
                outcomes["any_craps"] = "win"
            else:
                outcomes["any_craps"] = "lose"

        self.point = new_point
        total_payout = sum(payouts.values())
        return CrapsRollResult(
            d1=d1,
            d2=d2,
            total=total,
            prev_point=prev_point,
            new_point=new_point,
            phase_event=phase_event,
            callout=roll_callout(d1, d2, phase_event),
            payouts_cents=payouts,
            remaining_bets_cents=remaining,
            outcomes=outcomes,
            total_payout_cents=total_payout,
            total_removed_cents=removed_total,
            net_profit_cents=total_payout - removed_total,
        )


def _cents_to_chips(cents: int) -> list[int]:
    """Represent a grosze stake as chip denominations for clean stack drawing."""
    zl = max(0, cents // 100)
    if zl <= 0:
        return []
    chips: list[int] = []
    for denom, _col in reversed(CHIPS):
        while zl >= denom and len(chips) < 6:
            chips.append(denom)
            zl -= denom
    if not chips:
        chips.append(5)
    return chips


class CrapsApp:
    """Interactive Casino Craps table with animated 3D dice physics."""

    def __init__(self, root: tk.Toplevel | tk.Tk, casino=None):
        self.root = root
        self.casino = casino
        self.engine = CrapsEngine()

        saved = casino.load_game_state("craps", {}) if casino else {}
        if not isinstance(saved, dict):
            saved = {}

        raw_history = saved.get("history", [])
        self.history: list[dict] = []
        if isinstance(raw_history, list):
            for entry in raw_history[:HISTORY_LIMIT]:
                if isinstance(entry, dict) and 1 <= int(entry.get("d1", 0)) <= 6 and 1 <= int(entry.get("d2", 0)) <= 6:
                    self.history.append({
                        "d1": int(entry["d1"]),
                        "d2": int(entry["d2"]),
                        "event": str(entry.get("event", "continue")),
                    })

        raw_stats = saved.get("stats", {}) if isinstance(saved.get("stats", {}), dict) else {}
        self.stats = {
            "rolls": max(0, int(raw_stats.get("rolls", 0))),
            "points_hit": max(0, int(raw_stats.get("points_hit", 0))),
            "seven_outs": max(0, int(raw_stats.get("seven_outs", 0))),
            "best_streak": max(0, int(raw_stats.get("best_streak", 0))),
        }
        self.current_streak = 0
        self.sound_enabled = bool(saved.get("sound_enabled", True))
        self.turbo_enabled = bool(saved.get("turbo_enabled", False))

        self.selected_chip = 25
        self.drag_amount: int | None = None
        self.bets_cents: dict[str, int] = {spot: 0 for spot in ALL_SPOTS}
        self.bet_order: list[tuple[str, int]] = []
        self.last_comeout_bets: dict[str, int] = {}

        self.rolling = False
        self.pending_roll: CrapsRollResult | None = None
        self.pending_settled = True
        self.last_roll: CrapsRollResult | None = None
        self.flash_outcomes: dict[str, str] = {}
        self.flash_payouts: dict[str, int] = {}

        # Visual dice state in normalized arena coordinates (x in 0..1, y in 0..1, z >= 0)
        self.dice_visual = [
            {"x": 0.41, "y": 0.52, "z": 0.0, "val": 3, "angle": -0.05},
            {"x": 0.59, "y": 0.52, "z": 0.0, "val": 4, "angle": 0.06},
        ]
        self.wall_impact_alpha = 0.0
        self.puck_pos_x: float | None = None

        self.spot_rects: dict[str, tuple[float, float, float, float]] = {}
        self.point_centers: dict[int, tuple[float, float]] = {}
        self.off_puck_anchor: tuple[float, float] = (46.0, 44.0)
        self.message = "Postaw zakład (np. PASS LINE) i kliknij RZUĆ KOŚĆMI."
        self.is_fullscreen = False
        self._after_ids: list[str] = []

        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        win_w = min(1220, max(760, screen_w - 60))
        win_h = min(860, max(560, screen_h - 80))
        root.title("Craps · Stół 21")
        root.geometry(f"{win_w}x{win_h}")
        root.minsize(min(760, win_w), min(560, win_h))
        root.configure(bg=BG)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        root.protocol("WM_DELETE_WINDOW", self.close_app)

        self.build_ui()
        self.draw()
        self.loading_splash = show_loading_screen(self.root, "craps", duration_ms=1450)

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
    def total_bet_cents(self) -> int:
        return sum(self.bets_cents.values())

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
            "craps",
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
        top.pack(fill="x", padx=20, pady=(12, 8))
        tk.Label(top, text="⚄  CRAPS", bg=BG, fg=WHITE,
                 font=("Segoe UI", 21, "bold")).pack(side="left")
        tk.Label(top, text="STÓŁ KOŚCIANY   ·   VEGAS RULES", bg=BG, fg=GOLD,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(14, 0), pady=(7, 0))

        self.bank_label = tk.Label(top, text="", bg=BG, fg=GOLD, font=("Segoe UI", 14, "bold"))
        self.bank_label.pack(side="right", pady=(4, 0))

        if self.casino:
            tk.Button(
                top, text="‹  LOBBY", command=self.close_app,
                bg="#15372d", fg=WHITE, activebackground=GOLD, activeforeground=BG,
                relief="flat", font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2",
            ).pack(side="right", padx=(0, 10))

        self.fullscreen_button = tk.Button(
            top, text="⛶  PEŁNY EKRAN", command=self.toggle_fullscreen,
            bg="#15372d", fg=WHITE, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=11, pady=7, cursor="hand2",
        )
        self.fullscreen_button.pack(side="right", padx=(0, 8))

        tk.Button(
            top, text="?  ZASADY", command=self.show_rules,
            bg="#15372d", fg=SOFT_GOLD, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=10, pady=7, cursor="hand2",
        ).pack(side="right", padx=(0, 8))

        self.sound_button = tk.Button(
            top, text="", command=self.toggle_sound,
            bg="#15372d", fg=MUTED, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=9, pady=7, cursor="hand2",
        )
        self.sound_button.pack(side="right", padx=(0, 8))

        self.turbo_button = tk.Button(
            top, text="", command=self.toggle_turbo,
            bg="#15372d", fg=MUTED, activebackground=GOLD, activeforeground=BG,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=9, pady=7, cursor="hand2",
        )
        self.turbo_button.pack(side="right", padx=(0, 8))

        # Main felt table canvas (includes animated dice arena + full Craps betting layout)
        self.table = tk.Canvas(
            self.root, bg=FELT, highlightthickness=1, highlightbackground=FELT_BORDER,
        )
        self.table.pack(fill="both", expand=True, padx=20)
        self.table.bind("<Configure>", lambda _e: self.draw())
        self.table.bind("<Button-1>", self.click_table)
        self.table.bind("<Button-3>", self.right_click_table)

        # Roll history strip
        hist_bar = tk.Frame(self.root, bg=PANEL, highlightbackground="#255444", highlightthickness=1)
        hist_bar.pack(fill="x", padx=20, pady=(7, 0))
        hist_left = tk.Frame(hist_bar, bg=PANEL)
        hist_left.pack(side="left", padx=(12, 8), pady=5)
        tk.Label(hist_left, text="HISTORIA RZUTÓW", bg=PANEL, fg=GOLD,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.streak_label = tk.Label(hist_left, text="", bg=PANEL, fg=MUTED,
                                     font=("Segoe UI", 7, "bold"))
        self.streak_label.pack(anchor="w")
        self.history_canvas = tk.Canvas(hist_bar, height=44, bg=PANEL, highlightthickness=0)
        self.history_canvas.pack(side="left", fill="x", expand=True, padx=(4, 10), pady=4)
        self.history_canvas.bind("<Configure>", lambda _e: self.draw_history())

        # Bottom controls: chip tray + actions
        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=20, pady=(7, 3))

        chip_frame = tk.Frame(bottom, bg=BG)
        chip_frame.pack(side="left")
        tk.Label(
            chip_frame,
            text="KLIKNIJ LUB PRZECIĄGNIJ ŻETON NA POLE  ·  PRAWY KLIK ZDEJMUJE",
            bg=BG, fg=MUTED, font=("Segoe UI", 7, "bold"),
        ).pack(anchor="w", pady=(0, 2))
        self.chip_canvas = tk.Canvas(chip_frame, width=396, height=46, bg=BG, highlightthickness=0)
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
            ("clear", "ZDEJMIJ", False),
            ("rebet", "POWTÓRZ", False),
            ("roll", "⚄  RZUĆ KOŚĆMI", True),
        ]
        for key, label, primary in button_defs:
            btn = tk.Button(
                action_frame,
                text=label,
                command=lambda k=key: self.handle_action(k),
                bg="#d8b66d" if primary else "#15372d",
                fg="#0e201a" if primary else WHITE,
                activebackground=GOLD,
                activeforeground=BG,
                disabledforeground="#58746a",
                relief="flat",
                font=("Segoe UI", 9, "bold"),
                padx=13 if primary else 11,
                pady=9,
                cursor="hand2",
            )
            btn.pack(side="left", padx=(6, 0))
            self.buttons[key] = btn

        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill="x", padx=22, pady=(2, 9))
        self.status_label = tk.Label(footer, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.status_label.pack(side="left")
        tk.Label(
            footer,
            text="PASS / DON’T PASS 1:1  ·  FREE ODDS 0% PRZEWAGI  ·  PLACE 9:5 / 7:5 / 7:6  ·  FIELD 3×12",
            bg=BG, fg="#6d8f82", font=("Segoe UI", 8, "bold"),
        ).pack(side="right")

        self._refresh_toggles()

    def _refresh_toggles(self) -> None:
        self.sound_button.configure(
            text="♪  DŹWIĘK: WŁ" if self.sound_enabled else "♪  DŹWIĘK: WYŁ",
            fg=SOFT_GOLD if self.sound_enabled else "#69857a",
        )
        self.turbo_button.configure(
            text="⚡ TURBO: WŁ" if self.turbo_enabled else "⚡ TURBO: WYŁ",
            bg="#215444" if self.turbo_enabled else "#15372d",
            fg=SOFT_GOLD if self.turbo_enabled else MUTED,
        )

    def toggle_sound(self) -> None:
        self.sound_enabled = not self.sound_enabled
        self._refresh_toggles()
        self._save_state()

    def toggle_turbo(self) -> None:
        self.turbo_enabled = not self.turbo_enabled
        self._refresh_toggles()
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
            "Zasady · Craps (Vegas Rules)",
            "• COME-OUT ROLL (krążek OFF):\n"
            "  – 7 lub 11: wygrywa PASS LINE (1:1), przegrywa DON’T PASS.\n"
            "  – 2 lub 3: wygrywa DON’T PASS (1:1), przegrywa PASS LINE.\n"
            "  – 12 (Bar 12): przegrywa PASS LINE, DON’T PASS zwraca stawkę (push).\n"
            "  – 4, 5, 6, 8, 9 lub 10: ustala PUNKT (krążek ON).\n\n"
            "• FAZA PUNKTU (krążek ON):\n"
            "  – Trafienie Punktu przed 7: wygrywa PASS LINE i PASS ODDS.\n"
            "  – Wyrzucenie 7 (Seven Out): wygrywa DON’T PASS i LAY ODDS; przegrywają zakłady PASS i PLACE.\n\n"
            "• ZAKŁADY DODATKOWE:\n"
            "  – PASS ODDS / LAY ODDS (dostępne przy ON): prawdziwe kursy (0% przewagi kasyna).\n"
            "  – PLACE 4/10 (9:5), 5/9 (7:5), 6/8 (7:6): działają przy ON, po trafieniu wypłacają zysk i zostają na stole.\n"
            "  – HARDWAYS 4/10 (7:1), 6/8 (9:1): wygrywają na dublet (np. 3+3), przegrywają na 7 lub easy.\n"
            "  – FIELD (1 rzut): 3,4,9,10,11 → 1:1; 2 → 2:1; 12 → 3:1.\n"
            "  – ANY 7 (1 rzut): 4:1  ·  ANY CRAPS 2/3/12 (1 rzut): 7:1.",
            parent=self.root,
        )

    def can_bet_spot(self, spot: str) -> tuple[bool, str]:
        point = self.engine.point
        if spot in ("pass", "dont_pass") and point is not None:
            return False, "PASS / DON’T PASS obstawiasz przed ustaleniem punktu (OFF). Użyj ODDS lub PLACE."
        if spot == "pass_odds":
            if point is None or self.bets_cents["pass"] <= 0:
                return False, "PASS ODDS wymaga aktywnego zakładu PASS LINE przy ustalonym punkcie (ON)."
        if spot == "dont_pass_odds":
            if point is None or self.bets_cents["dont_pass"] <= 0:
                return False, "LAY ODDS wymaga aktywnego zakładu DON’T PASS przy ustalonym punkcie (ON)."
        return True, ""

    def is_spot_locked(self, spot: str) -> bool:
        return self.engine.point is not None and spot in CONTRACT_SPOTS

    def spot_at(self, x: float, y: float) -> str | None:
        for spot, (x1, y1, x2, y2) in self.spot_rects.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return spot
        return None

    def place_chip(self, spot: str, amount_zl: int) -> bool:
        if self.rolling:
            return False
        allowed, reason = self.can_bet_spot(spot)
        if not allowed:
            self.message = reason
            self.draw()
            return False
        if self.bankroll < amount_zl:
            self.message = f"Za mało środków na żeton {amount_zl} zł."
            self.draw()
            return False

        self.bankroll -= amount_zl
        self.bets_cents[spot] += amount_zl * 100
        self.bet_order.append((spot, amount_zl * 100))
        self.flash_outcomes.clear()
        self.flash_payouts.clear()
        self._play_sfx("chip")
        label = SPOT_META[spot][0]
        self.message = (
            f"{label}: {format_amount(self.bets_cents[spot] / 100.0)} zł · "
            f"Na stole: {format_amount(self.total_bet_cents / 100.0)} zł."
        )
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()
        self.draw()
        return True

    def remove_spot_bet(self, spot: str) -> bool:
        if self.rolling:
            return False
        if self.is_spot_locked(spot):
            self.message = "Zakład PASS / DON’T PASS jest zablokowany do rozstrzygnięcia punktu."
            self.draw()
            return False
        if self.bets_cents[spot] <= 0:
            return False

        # Undo last chip placed on this spot, or clear entire spot if remaining from prior roll.
        refund_cents = 0
        for idx in range(len(self.bet_order) - 1, -1, -1):
            if self.bet_order[idx][0] == spot:
                _, refund_cents = self.bet_order.pop(idx)
                refund_cents = min(refund_cents, self.bets_cents[spot])
                break
        if refund_cents == 0:
            refund_cents = self.bets_cents[spot]

        self.bets_cents[spot] -= refund_cents
        self.bankroll += round(refund_cents / 100.0, 2)
        self._play_sfx("chip")
        self.message = f"Zdjęto {format_amount(refund_cents / 100.0)} zł z pola {SPOT_META[spot][0]}."
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()
        self.draw()
        return True

    def click_table(self, event) -> None:
        if self.rolling:
            return
        spot = self.spot_at(event.x, event.y)
        if spot is not None:
            self.place_chip(spot, self.selected_chip)

    def right_click_table(self, event) -> str:
        if self.rolling:
            return "break"
        spot = self.spot_at(event.x, event.y)
        if spot is not None:
            self.remove_spot_bet(spot)
        return "break"

    def begin_chip_drag(self, event) -> None:
        if self.rolling:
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
            self.table.create_oval(tx - 18, ty - 18, tx + 18, ty + 18,
                                   fill=color, outline=WHITE, width=2, tags="drag-ghost")
            self.table.create_text(tx, ty, text=str(self.drag_amount), fill="#151515",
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
        if self.rolling:
            return
        if key == "undo":
            for idx in range(len(self.bet_order) - 1, -1, -1):
                spot, cents = self.bet_order[idx]
                if not self.is_spot_locked(spot) and self.bets_cents[spot] > 0:
                    del self.bet_order[idx]
                    refund = min(cents, self.bets_cents[spot])
                    self.bets_cents[spot] -= refund
                    self.bankroll += round(refund / 100.0, 2)
                    self._play_sfx("chip")
                    self.message = f"Cofnięto {format_amount(refund / 100.0)} zł z {SPOT_META[spot][0]}."
                    if self.casino:
                        self.casino.save_bankroll()
                        self.casino.refresh_wallet()
                    self.draw()
                    return
        elif key == "clear":
            refund = 0
            for spot in ALL_SPOTS:
                if not self.is_spot_locked(spot) and self.bets_cents[spot] > 0:
                    refund += self.bets_cents[spot]
                    self.bets_cents[spot] = 0
            self.bet_order = [(s, c) for s, c in self.bet_order if self.bets_cents[s] > 0]
            if refund > 0:
                self.bankroll += round(refund / 100.0, 2)
                self._play_sfx("chip")
                self.message = f"Zdjęto niezablokowane zakłady ({format_amount(refund / 100.0)} zł)."
                if self.casino:
                    self.casino.save_bankroll()
                    self.casino.refresh_wallet()
                self.draw()
        elif key == "rebet":
            self.apply_rebet()
        elif key == "roll":
            self.start_roll()

    def apply_rebet(self) -> None:
        if self.rolling or not self.last_comeout_bets:
            return
        needed_cents = 0
        to_add: dict[str, int] = {}
        for spot, cents in self.last_comeout_bets.items():
            if cents <= 0:
                continue
            allowed, _ = self.can_bet_spot(spot)
            if allowed and self.bets_cents[spot] == 0:
                to_add[spot] = cents
                needed_cents += cents
        if needed_cents <= 0:
            return
        if round(self.bankroll * 100) < needed_cents:
            self.message = f"Za mało środków na powtórzenie ({format_amount(needed_cents / 100.0)} zł)."
            self.draw()
            return
        self.bankroll -= round(needed_cents / 100.0, 2)
        for spot, cents in to_add.items():
            self.bets_cents[spot] += cents
            self.bet_order.append((spot, cents))
        self.flash_outcomes.clear()
        self.flash_payouts.clear()
        self._play_sfx("chip")
        self.message = f"Powtórzono zakłady ({format_amount(needed_cents / 100.0)} zł)."
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()
        self.draw()

    def start_roll(self, forced_dice: tuple[int, int] | None = None) -> None:
        if self.rolling:
            return
        if self.total_bet_cents <= 0:
            self.message = "Postaw co najmniej jeden zakład przed rzutem kośćmi."
            self.draw()
            return

        if self.engine.point is None:
            self.last_comeout_bets = {spot: cents for spot, cents in self.bets_cents.items() if cents > 0}
        self.bet_order.clear()
        self.flash_outcomes.clear()
        self.flash_payouts.clear()

        d1, d2 = forced_dice if forced_dice else (None, None)
        result = self.engine.resolve_roll(self.bets_cents, d1=d1, d2=d2)
        self.pending_roll = result
        self.pending_settled = False
        self.rolling = True
        self.message = "Kości w grze! Rzut o ściankę…"
        self._play_sfx("dice")
        self.draw()

        frames = self._build_dice_trajectory(result.d1, result.d2, turbo=self.turbo_enabled)
        self._animate_dice(frames, 0)

    def _build_dice_trajectory(self, final_d1: int, final_d2: int, *, turbo: bool) -> list[dict]:
        """Generate smooth physics-style flight, backboard bounce, and damped settle frames."""
        rng = random.Random()
        total_frames = 10 if turbo else 30
        bounce_frame = int(total_frames * 0.44)
        frames: list[dict] = []

        # Randomized subtle offsets so every throw feels organic
        y1_start, y2_start = 0.36 + rng.uniform(-0.05, 0.05), 0.66 + rng.uniform(-0.05, 0.05)
        y1_wall, y2_wall = 0.30 + rng.uniform(-0.06, 0.06), 0.70 + rng.uniform(-0.06, 0.06)
        x1_end = 0.40 + rng.uniform(-0.03, 0.02)
        x2_end = 0.60 + rng.uniform(-0.02, 0.03)
        y1_end = 0.47 + rng.uniform(-0.05, 0.05)
        y2_end = 0.56 + rng.uniform(-0.05, 0.05)
        spin1 = rng.choice((-1, 1)) * rng.uniform(5.0, 7.5)
        spin2 = rng.choice((-1, 1)) * rng.uniform(5.0, 7.5)

        for idx in range(total_frames):
            t = idx / max(1, total_frames - 1)
            if idx <= bounce_frame:
                # Flight from shooter on left toward right rubber bumper wall
                u = idx / max(1, bounce_frame)
                x1 = 0.08 + (0.87 - 0.08) * (u ** 0.85)
                x2 = 0.06 + (0.84 - 0.06) * (u ** 0.90)
                y1 = y1_start + (y1_wall - y1_start) * u
                y2 = y2_start + (y2_wall - y2_start) * u
                z1 = abs(math.sin(u * math.pi * 1.45)) * (1.0 - 0.25 * u)
                z2 = abs(math.sin((u + 0.12) * math.pi * 1.45)) * (1.0 - 0.25 * u)
                wall_flash = max(0.0, (u - 0.82) / 0.18)
            else:
                # Ricochet back off the diamond wall + damped felt bounces
                v = (idx - bounce_frame) / max(1, total_frames - 1 - bounce_frame)
                ease = 1.0 - (1.0 - v) ** 2.3
                x1 = 0.87 + (x1_end - 0.87) * ease
                x2 = 0.84 + (x2_end - 0.84) * ease
                y1 = y1_wall + (y1_end - y1_wall) * ease
                y2 = y2_wall + (y2_end - y2_wall) * ease
                damp = (1.0 - v) ** 1.65
                z1 = abs(math.sin(v * math.pi * 2.5)) * 0.72 * damp
                z2 = abs(math.sin((v + 0.09) * math.pi * 2.5)) * 0.68 * damp
                wall_flash = max(0.0, 1.0 - v * 4.5)

            angle_damp = (1.0 - t) ** 1.7
            a1 = spin1 * angle_damp + (-0.06 * t)
            a2 = spin2 * angle_damp + (0.05 * t)

            if idx >= total_frames - 3:
                v1, v2 = final_d1, final_d2
                if idx == total_frames - 1:
                    z1 = z2 = 0.0
            else:
                v1 = ((idx * 3 + final_d1) % 6) + 1
                v2 = ((idx * 5 + final_d2 + 2) % 6) + 1

            frames.append({
                "dice": [
                    {"x": x1, "y": y1, "z": z1, "val": v1, "angle": a1},
                    {"x": x2, "y": y2, "z": z2, "val": v2, "angle": a2},
                ],
                "wall": wall_flash,
            })
        return frames

    def _animate_dice(self, frames: list[dict], index: int) -> None:
        if not self.table.winfo_exists():
            return
        if index >= len(frames):
            self._finish_roll()
            return
        frame = frames[index]
        self.dice_visual = frame["dice"]
        self.wall_impact_alpha = frame["wall"]
        self.draw()
        delay = 18 if self.turbo_enabled else 24
        self._schedule(delay, lambda: self._animate_dice(frames, index + 1))

    def _apply_pending_settlement(self) -> None:
        if self.pending_settled or not self.pending_roll:
            return
        res = self.pending_roll
        self.pending_settled = True
        self.bets_cents = dict(res.remaining_bets_cents)
        self.bankroll += round(res.total_payout_cents / 100.0, 2)
        self.last_roll = res
        self.flash_outcomes = dict(res.outcomes)
        self.flash_payouts = dict(res.payouts_cents)

        self.stats["rolls"] += 1
        if res.phase_event == "point_hit":
            self.stats["points_hit"] += 1
        if res.phase_event == "seven_out":
            self.stats["seven_outs"] += 1
            self.current_streak = 0
        else:
            self.current_streak += 1
            if self.current_streak > self.stats["best_streak"]:
                self.stats["best_streak"] = self.current_streak

        self.history.insert(0, {"d1": res.d1, "d2": res.d2, "event": res.phase_event})
        self.history = self.history[:HISTORY_LIMIT]
        self._save_state()
        if self.casino:
            self.casino.save_bankroll()
            self.casino.refresh_wallet()

    def _finish_roll(self) -> None:
        if not self.pending_roll:
            return
        res = self.pending_roll
        self._apply_pending_settlement()
        self.rolling = False
        self.wall_impact_alpha = 0.0

        pay_zl = res.total_payout_cents / 100.0
        net_zl = res.net_profit_cents / 100.0
        if res.net_profit_cents > 0:
            self.message = (
                f"{res.callout} ({res.d1}+{res.d2})   ·   "
                f"Wypłata: {format_amount(pay_zl)} zł  (+{format_amount(net_zl)} zł)"
            )
        elif res.total_payout_cents > 0:
            self.message = f"{res.callout} ({res.d1}+{res.d2})   ·   Zwrot: {format_amount(pay_zl)} zł"
        else:
            self.message = f"{res.callout} ({res.d1}+{res.d2})"

        self.draw()
        if res.net_profit_cents > 0:
            self._play_sfx("win")
            self.show_win_banner(net_zl)

    def _draw_die(self, cx: float, cy: float, size: float, die: dict, glow: bool = False) -> None:
        c = self.table
        z = die["z"]
        angle = die["angle"]
        scale = 1.0 + 0.24 * z
        half = (size * scale) / 2.0
        lift_y = z * 34.0

        # Ground contact / airborne shadow on the felt
        sh_x = cx + 6 + z * 16
        sh_y = cy + 7 + z * 14
        sh_r = half * (1.0 - 0.16 * z)
        c.create_oval(
            sh_x - sh_r, sh_y - sh_r * 0.72, sh_x + sh_r, sh_y + sh_r * 0.72,
            fill="#062219", outline="", tags="ui",
        )

        # Die center lifted by bounce height z
        dy_c = cy - lift_y
        ca, sa = math.cos(angle), math.sin(angle)

        def rot(px: float, py: float) -> tuple[float, float]:
            return cx + px * ca - py * sa, dy_c + px * sa + py * ca

        # Subtle 3D beveled depth extrusion underneath
        depth = max(4.0, size * 0.14)
        base_corners = [(-half, -half), (half, -half), (half, half), (-half, half)]
        extruded = []
        for px, py in base_corners:
            rx, ry = rot(px, py)
            extruded.extend((rx + depth * 0.55, ry + depth * 0.75))
        c.create_polygon(*extruded, fill=DICE_DARK, outline="#550b14", width=1, tags="ui")

        # Main casino translucent crimson top face
        face_pts = []
        for px, py in base_corners:
            face_pts.extend(rot(px, py))
        c.create_polygon(
            *face_pts,
            fill=DICE_RED,
            outline=SOFT_GOLD if glow else DICE_SHINE,
            width=2 if glow else 1,
            tags="ui",
        )

        # Glossy inner bevel highlight
        inner_half = half * 0.84
        inner_pts = []
        for px, py in ((-inner_half, -inner_half), (inner_half, -inner_half),
                       (inner_half, inner_half), (-inner_half, inner_half)):
            inner_pts.extend(rot(px, py))
        c.create_polygon(*inner_pts, fill="", outline="#e04f5e", width=1, tags="ui")

        # Ivory recessed pips
        pip_r = max(2.8, half * 0.17)
        for ox, oy in PIP_COORDS[die["val"]]:
            px, py = rot(ox * size * scale, oy * size * scale)
            c.create_oval(px - pip_r, py - pip_r, px + pip_r, py + pip_r,
                          fill="#fffaf0", outline="#7a121f", width=1, tags="ui")

    def draw(self) -> None:
        if not hasattr(self, "table") or not self.table.winfo_exists():
            return
        c = self.table
        c.delete("ui")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 120 or h < 120:
            self._refresh_chrome()
            return

        self.spot_rects = {}
        self.point_centers = {}
        pad = 14.0

        # Outer mahogany trim + felt rail
        c.create_rectangle(6, 6, w - 6, h - 6, fill=FELT, outline=FELT_BORDER, width=2, tags="ui")

        # --- TOP BAND: Animated Dice Arena (left ~52%) + Point Numbers Row (right ~48% or stacked cleanly) ---
        # Layout splits cleanly vertically:
        #   Row 1 (top 34%): Left = Dice Pit & Bumper Wall | Right = Hardways & Prop Bets
        #   Row 2 (middle 20%): 6 Place/Point Boxes (4, 5, 6, 8, 9, 10) with animated ON/OFF Puck
        #   Row 3 (bottom 36%): Field + Pass Line + Pass Odds + Don't Pass + Lay Odds
        top_h = max(132.0, h * 0.34)
        mid_top = pad + top_h + 8.0
        mid_h = max(72.0, h * 0.19)
        bot_top = mid_top + mid_h + 8.0
        bot_bottom = max(bot_top + 116.0, h - 34.0)

        arena_w = max(290.0, (w - 2 * pad - 10.0) * 0.54)
        ax1, ay1, ax2, ay2 = pad, pad, pad + arena_w, pad + top_h

        # Dice Arena pit
        c.create_rectangle(ax1, ay1, ax2, ay2, fill=FELT_DARK, outline=LINE_GOLD, width=2, tags="ui")
        c.create_text(ax1 + 12, ay1 + 12, text="TOR RZUTU", fill=MUTED,
                      font=("Segoe UI", 8, "bold"), anchor="nw", tags="ui")

        # Rubber diamond-pyramid backboard wall on right edge of arena
        wall_x = ax2 - 14
        wall_color = SOFT_GOLD if self.wall_impact_alpha > 0.25 else "#8d323e"
        c.create_rectangle(wall_x, ay1 + 2, ax2 - 2, ay2 - 2, fill="#581a23", outline=wall_color, width=1, tags="ui")
        step_y = 14
        y_cursor = ay1 + 8
        while y_cursor < ay2 - 8:
            c.create_polygon(
                wall_x, y_cursor,
                wall_x - 5, y_cursor + step_y / 2,
                wall_x, y_cursor + step_y,
                fill="#7a2531", outline=wall_color, width=1, tags="ui",
            )
            y_cursor += step_y

        # Impact ripple when dice slam into the diamond bumper
        if self.wall_impact_alpha > 0.05:
            r = 12 + (1.0 - self.wall_impact_alpha) * 28
            ry = (ay1 + ay2) / 2
            c.create_oval(wall_x - r, ry - r, wall_x + r, ry + r,
                          outline=SOFT_GOLD, width=2, tags="ui")

        # Status callout badge inside arena
        if not self.rolling and self.last_roll is not None:
            badge_col = (
                WIN_GREEN if self.last_roll.phase_event in ("natural", "point_hit")
                else LOSE_RED if self.last_roll.phase_event in ("craps", "seven_out")
                else SOFT_GOLD
            )
            c.create_text((ax1 + wall_x) / 2, ay2 - 14, text=self.last_roll.callout,
                          fill=badge_col, font=("Segoe UI", 9, "bold"), tags="ui")
        else:
            phase_txt = (
                "COME-OUT ROLL  ·  KRĄŻEK OFF"
                if self.engine.point is None
                else f"FAZA PUNKTU  ·  CEL: {self.engine.point}"
            )
            c.create_text((ax1 + wall_x) / 2, ay2 - 14, text=phase_txt,
                          fill=SOFT_GOLD if self.engine.point else MUTED,
                          font=("Segoe UI", 8, "bold"), tags="ui")

        # Draw both 3D animated dice inside arena
        die_size = min(44.0, max(30.0, (ay2 - ay1) * 0.30))
        inner_w = max(80.0, (wall_x - 24) - (ax1 + 24))
        inner_h = max(60.0, (ay2 - 30) - (ay1 + 26))
        glow_dice = not self.rolling and self.last_roll is not None and self.last_roll.net_profit_cents > 0
        for die in self.dice_visual:
            dx = ax1 + 24 + die["x"] * inner_w
            dy = ay1 + 26 + die["y"] * inner_h
            self._draw_die(dx, dy, die_size, die, glow=glow_dice)

        # --- TOP RIGHT: Proposition & Hardways Box ---
        px1, py1, px2, py2 = ax2 + 10.0, pad, w - pad, pad + top_h
        prop_w = px2 - px1
        prop_h = py2 - py1
        row_gap = 6.0
        top_prop_h = (prop_h - 2 * row_gap) * 0.34
        hard_h = (prop_h - top_prop_h - 2 * row_gap) / 2.0

        # One-roll props: ANY 7 and ANY CRAPS
        half_pw = (prop_w - row_gap) / 2.0
        self._draw_zone("any_7", px1, py1, px1 + half_pw, py1 + top_prop_h, "#3c1a24", "#e87e88")
        self._draw_zone("any_craps", px1 + half_pw + row_gap, py1, px2, py1 + top_prop_h, "#381c2c", "#d596f0")

        # Hardways 2x2 grid
        hy1 = py1 + top_prop_h + row_gap
        hy2 = hy1 + hard_h + row_gap
        self._draw_zone("hard_4", px1, hy1, px1 + half_pw, hy1 + hard_h, "#1a3440", "#76d0e3")
        self._draw_zone("hard_6", px1 + half_pw + row_gap, hy1, px2, hy1 + hard_h, "#1a3440", "#76d0e3")
        self._draw_zone("hard_8", px1, hy2, px1 + half_pw, py2, "#1a3440", "#76d0e3")
        self._draw_zone("hard_10", px1 + half_pw + row_gap, hy2, px2, py2, "#1a3440", "#76d0e3")

        # --- MIDDLE BAND: Dealer OFF Dock + 6 Point / Place Boxes (4, 5, 6, 8, 9, 10) ---
        off_w = 64.0
        self.off_puck_anchor = (pad + off_w / 2, mid_top + mid_h / 2)
        c.create_rectangle(pad, mid_top, pad + off_w, mid_top + mid_h,
                           fill=FELT_DARK, outline="#4e7d6c", width=1, tags="ui")
        c.create_text(pad + off_w / 2, mid_top + 11, text="PUCK", fill=MUTED,
                      font=("Segoe UI", 7, "bold"), tags="ui")

        boxes_x1 = pad + off_w + 8.0
        boxes_w = (w - pad) - boxes_x1
        box_gap = 6.0
        box_w = (boxes_w - 5 * box_gap) / 6.0
        for idx, num in enumerate(POINT_NUMBERS):
            spot = f"place_{num}"
            bx1 = boxes_x1 + idx * (box_w + box_gap)
            bx2 = bx1 + box_w
            is_point = self.engine.point == num
            self.point_centers[num] = ((bx1 + bx2) / 2, mid_top + 19)
            fill = "#195c45" if is_point else "#103f30"
            accent = SOFT_GOLD if is_point else LINE_GOLD
            self._draw_zone(spot, bx1, mid_top, bx2, mid_top + mid_h, fill, accent,
                            big_number=str(num), show_off_tag=(self.engine.point is None and self.bets_cents[spot] > 0))

        # Draw Dealer ON / OFF Puck on active point or OFF dock
        if self.engine.point is not None and self.engine.point in self.point_centers:
            puck_x, puck_y = self.point_centers[self.engine.point]
            puck_fill, puck_fg, puck_txt = PUCK_ON_BG, "#141414", "ON"
        else:
            puck_x, puck_y = self.off_puck_anchor
            puck_fill, puck_fg, puck_txt = PUCK_OFF_BG, WHITE, "OFF"
        c.create_oval(puck_x - 16, puck_y - 16, puck_x + 16, puck_y + 16,
                      fill=puck_fill, outline=GOLD, width=2, tags="ui")
        c.create_text(puck_x, puck_y, text=puck_txt, fill=puck_fg,
                      font=("Segoe UI", 8, "bold"), tags="ui")

        # --- BOTTOM BAND: FIELD (top) + PASS / PASS ODDS / DON'T PASS / LAY ODDS ---
        bot_h = bot_bottom - bot_top
        field_h = max(44.0, bot_h * 0.36)
        line_top = bot_top + field_h + 7.0
        usable_w = w - 2 * pad

        self._draw_zone("field", pad, bot_top, w - pad, bot_top + field_h, "#193a47", "#74dcf0")

        # Bottom row: Pass Line (35%), Pass Odds (15%), Don't Pass (35%), Lay Odds (15%)
        g = 7.0
        w_pass = (usable_w - 3 * g) * 0.34
        w_odds = (usable_w - 3 * g) * 0.16
        x = pad
        self._draw_zone("pass", x, line_top, x + w_pass, bot_bottom, "#134e39", "#69e0a6")
        x += w_pass + g
        self._draw_zone("pass_odds", x, line_top, x + w_odds, bot_bottom, "#123f31", SOFT_GOLD,
                        dimmed=(self.engine.point is None or self.bets_cents["pass"] <= 0))
        x += w_odds + g
        self._draw_zone("dont_pass", x, line_top, x + w_pass, bot_bottom, "#3b1c26", "#f0858e")
        x += w_pass + g
        self._draw_zone("dont_pass_odds", x, line_top, w - pad, bot_bottom, "#2f1720", SOFT_GOLD,
                        dimmed=(self.engine.point is None or self.bets_cents["dont_pass"] <= 0))

        # Status bar message at bottom of felt
        c.create_text(w / 2, h - 16, text=self.message, fill=WHITE,
                      font=("Segoe UI", 9, "bold"), tags="ui")

        self._refresh_chrome()

    def _draw_zone(
        self,
        spot: str,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        fill: str,
        accent: str,
        *,
        big_number: str | None = None,
        show_off_tag: bool = False,
        dimmed: bool = False,
    ) -> None:
        c = self.table
        self.spot_rects[spot] = (x1, y1, x2, y2)
        stake_cents = self.bets_cents[spot]
        outcome = self.flash_outcomes.get(spot)
        payout_cents = self.flash_payouts.get(spot, 0)

        if outcome == "win":
            outline, width_px = WIN_GREEN, 3
        elif outcome == "push":
            outline, width_px = SOFT_GOLD, 2
        elif outcome == "lose":
            outline, width_px = LOSE_RED, 2
        elif stake_cents > 0:
            outline, width_px = accent, 2
        else:
            outline, width_px = "#2f5f4f" if dimmed else "#4a826f", 1

        c.create_rectangle(x1, y1, x2, y2, fill="#0b2820" if dimmed else fill,
                           outline=outline, width=width_px, tags="ui")

        title, odds = SPOT_META[spot]
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        box_w = x2 - x1

        if big_number:
            c.create_text(cx, y1 + 18, text=big_number,
                          fill=SOFT_GOLD if self.engine.point == int(big_number) else WHITE,
                          font=("Segoe UI", 15, "bold"), tags="ui")
            c.create_text(cx, y1 + 35, text=odds, fill=MUTED,
                          font=("Segoe UI", 7, "bold"), tags="ui")
        else:
            hdr_font = ("Segoe UI", 8 if box_w >= 135 else 7, "bold")
            hdr_text = f"{title}  ·  {odds}" if box_w >= 175 else title
            c.create_text(cx, y1 + 13, text=hdr_text,
                          fill="#6e8d82" if dimmed else (WIN_GREEN if outcome == "win" else WHITE),
                          font=hdr_font, tags="ui")
            if box_w < 175:
                c.create_text(cx, y1 + 25, text=odds, fill="#68857b" if dimmed else MUTED,
                              font=("Segoe UI", 7, "bold"), tags="ui")

        if show_off_tag:
            c.create_text(x2 - 6, y1 + 8, text="OFF", fill="#f0c869",
                          font=("Segoe UI", 6, "bold"), anchor="ne", tags="ui")
        elif self.is_spot_locked(spot) and stake_cents > 0:
            c.create_text(x2 - 6, y1 + 8, text="LOCK", fill=SOFT_GOLD,
                          font=("Segoe UI", 6, "bold"), anchor="ne", tags="ui")

        if stake_cents > 0:
            chips = _cents_to_chips(stake_cents)
            chip_y = y2 - 15
            chip_x = x1 + 18 if box_w > 92 else cx - 22
            for idx, denom in enumerate(chips[:4]):
                yy = chip_y - idx * 3
                c.create_oval(chip_x - 10, yy - 7, chip_x + 10, yy + 7,
                              fill=dict(CHIPS).get(denom, GOLD), outline=WHITE, width=1, tags="ui")
            label_x = cx + 8 if box_w > 92 else cx + 6
            c.create_text(label_x, y2 - 14, text=f"{format_amount(stake_cents / 100.0)} zł",
                          fill=SOFT_GOLD, font=("Segoe UI", 8 if box_w < 120 else 9, "bold"), tags="ui")

        if outcome == "win" and payout_cents > 0:
            c.create_text(x2 - 6, y2 - 8, text=f"+{format_amount(payout_cents / 100.0)} zł",
                          fill=WIN_GREEN, font=("Segoe UI", 8, "bold"), anchor="se", tags="ui")

    def _refresh_chrome(self) -> None:
        self.bank_label.configure(text=f"BUDŻET  {format_amount(self.bankroll)}  zł")
        point_str = f"Punkt: {self.engine.point} (ON)" if self.engine.point else "Come-Out (OFF)"
        self.status_label.configure(
            text=(
                f"{point_str}   ·   Rzuty: {self.stats['rolls']}   ·   "
                f"Trafione punkty: {self.stats['points_hit']}   ·   "
                f"Na stole: {format_amount(self.total_bet_cents / 100.0)} zł"
            )
        )
        self.streak_label.configure(
            text=f"Seria: {self.current_streak}  ·  Rekord: {self.stats['best_streak']}"
        )
        self.draw_chips()
        self.draw_history()

        has_removable = any(
            not self.is_spot_locked(spot) and cents > 0
            for spot, cents in self.bets_cents.items()
        )
        has_undoable = any(
            not self.is_spot_locked(spot) and self.bets_cents[spot] > 0
            for spot, _ in self.bet_order
        )
        can_rebet = (
            not self.rolling
            and bool(self.last_comeout_bets)
            and any(
                self.can_bet_spot(s)[0] and self.bets_cents[s] == 0 and c > 0
                for s, c in self.last_comeout_bets.items()
            )
        )
        self.buttons["undo"].configure(state="normal" if (not self.rolling and has_undoable) else "disabled")
        self.buttons["clear"].configure(state="normal" if (not self.rolling and has_removable) else "disabled")
        self.buttons["rebet"].configure(state="normal" if can_rebet else "disabled")
        self.buttons["roll"].configure(
            state="normal" if (not self.rolling and self.total_bet_cents > 0) else "disabled"
        )

    def draw_chips(self) -> None:
        if not hasattr(self, "chip_canvas") or not self.chip_canvas.winfo_exists():
            return
        self.chip_canvas.delete("all")
        for idx, (amount, color) in enumerate(CHIPS):
            x = 33 + idx * 66
            disabled = self.rolling or self.bankroll < amount
            fill = "#3a4e46" if disabled else color
            selected = amount == self.selected_chip
            self.chip_canvas.create_oval(
                x - 19, 4, x + 19, 42,
                fill=fill, outline=SOFT_GOLD if selected else WHITE,
                width=3 if selected else 1,
            )
            self.chip_canvas.create_text(
                x, 23, text=str(amount), fill="#151515", font=("Segoe UI", 8, "bold")
            )

    def draw_history(self) -> None:
        if not hasattr(self, "history_canvas") or not self.history_canvas.winfo_exists():
            return
        c = self.history_canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 60:
            return
        if not self.history:
            c.create_text(w / 2, h / 2, text="Wyniki rzutów pojawią się po pierwszym rzucie kośćmi",
                          fill="#75968a", font=("Segoe UI", 8))
            return
        pill_w = 40
        max_items = max(1, int((w - 8) // pill_w))
        for idx, item in enumerate(self.history[:max_items]):
            d1, d2 = item["d1"], item["d2"]
            total = d1 + d2
            ev = item["event"]
            fill = (
                "#1e6b4a" if ev in ("natural", "point_hit")
                else "#7a2531" if ev in ("craps", "seven_out")
                else "#5d4c1c" if ev == "point_set"
                else "#1a3c36"
            )
            cx = 22 + idx * pill_w
            cy = h / 2
            c.create_rectangle(
                cx - 17, cy - 17, cx + 17, cy + 17,
                fill=fill, outline=SOFT_GOLD if idx == 0 else "#4a7365",
                width=2 if idx == 0 else 1,
            )
            c.create_text(cx, cy - 4, text=str(total), fill=WHITE, font=("Segoe UI", 10, "bold"))
            c.create_text(cx, cy + 10, text=f"{d1}+{d2}", fill=MUTED, font=("Segoe UI", 6, "bold"))

    def show_win_banner(self, net_amount: float) -> None:
        c = self.table
        c.delete("win-banner")
        w, h = c.winfo_width(), c.winfo_height()
        x, y = w / 2, h * 0.44
        label = f"WYGRANA  +{format_amount(net_amount)} zł"
        c.create_rectangle(x - 185, y - 28, x + 185, y + 28,
                           fill="#08241c", outline=SOFT_GOLD, width=2, tags="win-banner")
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
                fade = ("#d7be7a", "#a79d6a", "#787c5d", "#4f5b4f", "#273b36", "#08241c")
                c.itemconfigure(title, fill=fade[min(frame - 14, len(fade) - 1)])
            self._schedule(80, lambda: animate(frame + 1))

        animate()

    def close_app(self) -> None:
        self._cancel_scheduled()
        # Settle any roll already in flight before exit.
        if not self.pending_settled and self.pending_roll is not None:
            self._apply_pending_settlement()
        # Refund all active chips sitting on the table so closing never forfeits funds.
        if self.total_bet_cents > 0:
            self.bankroll += round(self.total_bet_cents / 100.0, 2)
            self.bets_cents = {spot: 0 for spot in ALL_SPOTS}
            self.bet_order.clear()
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
