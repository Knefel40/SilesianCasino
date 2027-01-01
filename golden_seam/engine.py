"""Pure game rules for The Golden Seam. This module has no Tk dependencies."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal
from fractions import Fraction
import random
from typing import Any

from . import config


def round_fraction(value: Fraction) -> int:
    """Round a nonnegative rational number to integer cents, half up."""
    if value <= 0:
        return 0
    return (value.numerator * 2 + value.denominator) // (2 * value.denominator)


class SymbolGenerator:
    """Independent per-reel weighted RNG, optionally seeded for reproducible tests."""

    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed) if seed is not None else random.SystemRandom()
        self.distributions = []
        for reel_weights in config.REEL_WEIGHTS:
            base_symbols = list(reel_weights)
            base_weights = list(reel_weights.values())
            bonus_weights = reel_weights.copy()
            bonus_weights["RUNE"] = config.RUNE_WEIGHT_PER_REEL
            self.distributions.append((base_symbols, base_weights,
                                       list(bonus_weights), list(bonus_weights.values())))

    def symbol(self, reel: int, *, bonus: bool = False) -> str:
        base_symbols, base_weights, bonus_symbols, bonus_weights = self.distributions[reel]
        symbols, weights = (bonus_symbols, bonus_weights) if bonus else (base_symbols, base_weights)
        return self.rng.choices(symbols, weights=weights, k=1)[0]

    def board(self, *, bonus: bool = False) -> list[list[str]]:
        return [[self.symbol(reel, bonus=bonus) for _ in range(config.ROWS)]
                for reel in range(config.REELS)]

    def rune_value(self) -> int:
        values = list(config.RUNE_VALUE_WEIGHTS)
        weights = list(config.RUNE_VALUE_WEIGHTS.values())
        return self.rng.choices(values, weights=weights, k=1)[0]


@dataclass
class WayWin:
    symbol: str
    columns: int
    ways: int
    positions: list[tuple[int, int]]
    payout_cents: int
    raw_numerator: int
    raw_denominator: int

    @property
    def exact_cents(self) -> Fraction:
        return Fraction(self.raw_numerator, self.raw_denominator)

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["positions"] = [list(position) for position in self.positions]
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WayWin":
        return cls(data["symbol"], int(data["columns"]), int(data["ways"]),
                   [tuple(position) for position in data["positions"]],
                   int(data["payout_cents"]), int(data["raw_numerator"]),
                   int(data["raw_denominator"]))


class WinCalculator:
    """Counts left-to-right Ways wins and keeps the full-coverage normalization."""

    def calculate(self, board: list[list[str]], bet_cents: int, multiplier: int = 1,
                  payout_factor: Decimal = Decimal("1")):
        wins: list[WayWin] = []
        exact_total = Fraction(0, 1)
        for symbol, pays in config.PAYTABLE.items():
            counts: list[int] = []
            positions_by_reel: list[list[tuple[int, int]]] = []
            for reel in range(config.REELS):
                if symbol == "WILD":
                    matches = [(reel, row) for row in range(config.ROWS)
                               if board[reel][row] == "WILD"]
                else:
                    matches = [(reel, row) for row in range(config.ROWS)
                               if board[reel][row] in (symbol, "WILD")]
                positions_by_reel.append(matches)
                counts.append(len(matches))

            columns = 0
            ways = 1
            for count in counts:
                if count == 0:
                    break
                columns += 1
                ways *= count
            if columns < 3:
                continue

            payout_multiplier = pays[columns]
            raw = (Fraction(bet_cents * int(payout_multiplier * 100) * ways * multiplier,
                            100 * (config.ROWS ** columns)) * Fraction(payout_factor))
            exact_total += raw
            positions = [position for reel_positions in positions_by_reel[:columns]
                         for position in reel_positions]
            wins.append(WayWin(symbol, columns, ways, positions, round_fraction(raw),
                               raw.numerator, raw.denominator))
        return wins, exact_total


@dataclass
class CascadeResult:
    board: list[list[str]]
    wins: list[WayWin]
    multiplier: int
    payout_cents: int
    removed: list[tuple[int, int]]
    board_after: list[list[str]] | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "board": self.board,
            "wins": [win.to_dict() for win in self.wins],
            "multiplier": self.multiplier,
            "payout_cents": self.payout_cents,
            "removed": [list(position) for position in self.removed],
            "board_after": self.board_after,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CascadeResult":
        return cls(data["board"], [WayWin.from_dict(item) for item in data["wins"]],
                   int(data["multiplier"]), int(data["payout_cents"]),
                   [tuple(position) for position in data["removed"]], data["board_after"])


@dataclass
class SpinOutcome:
    kind: str
    bet_cents: int
    initial_board: list[list[str]]
    resolved_board: list[list[str]]
    scatter_count: int
    rune_values: list[int] = field(default_factory=list)
    rune_positions: list[tuple[int, int]] = field(default_factory=list)
    multiplier_before: int = 1
    multiplier_after: int = 1
    cascades: list[CascadeResult] = field(default_factory=list)
    total_payout_cents: int = 0
    bonus_started: dict[str, Any] | None = None
    retrigger_awarded: int = 0
    free_spins_remaining: int = 0
    bonus_finished: bool = False
    bonus_payout_cents: int = 0
    bonus_summary: dict[str, Any] | None = None
    max_win: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "bet_cents": self.bet_cents,
            "initial_board": self.initial_board,
            "resolved_board": self.resolved_board,
            "scatter_count": self.scatter_count,
            "rune_values": self.rune_values,
            "rune_positions": [list(position) for position in self.rune_positions],
            "multiplier_before": self.multiplier_before,
            "multiplier_after": self.multiplier_after,
            "cascades": [cascade.to_dict() for cascade in self.cascades],
            "total_payout_cents": self.total_payout_cents,
            "bonus_started": self.bonus_started,
            "retrigger_awarded": self.retrigger_awarded,
            "free_spins_remaining": self.free_spins_remaining,
            "bonus_finished": self.bonus_finished,
            "bonus_payout_cents": self.bonus_payout_cents,
            "bonus_summary": self.bonus_summary,
            "max_win": self.max_win,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SpinOutcome":
        return cls(
            kind=data["kind"], bet_cents=int(data["bet_cents"]),
            initial_board=data["initial_board"], resolved_board=data["resolved_board"],
            scatter_count=int(data["scatter_count"]), rune_values=data.get("rune_values", []),
            rune_positions=[tuple(p) for p in data.get("rune_positions", [])],
            multiplier_before=int(data.get("multiplier_before", 1)),
            multiplier_after=int(data.get("multiplier_after", 1)),
            cascades=[CascadeResult.from_dict(item) for item in data.get("cascades", [])],
            total_payout_cents=int(data.get("total_payout_cents", 0)),
            bonus_started=data.get("bonus_started"),
            retrigger_awarded=int(data.get("retrigger_awarded", 0)),
            free_spins_remaining=int(data.get("free_spins_remaining", 0)),
            bonus_finished=bool(data.get("bonus_finished", False)),
            bonus_payout_cents=int(data.get("bonus_payout_cents", 0)),
            bonus_summary=data.get("bonus_summary"), max_win=bool(data.get("max_win", False)),
        )


class GameStatistics:
    FIELDS = (
        "paid_spins", "paid_wins", "free_spins", "bonus_triggers", "bonus_buys",
        "retrigger_count", "total_staked_cents", "total_paid_cents", "bonus_paid_cents",
        "largest_win_cents", "max_win_count", "multiplier_peak_total", "multiplier_peak_samples",
    )

    def __init__(self, data: dict[str, int] | None = None):
        for name in self.FIELDS:
            setattr(self, name, int((data or {}).get(name, 0)))

    def to_dict(self) -> dict[str, int]:
        return {name: getattr(self, name) for name in self.FIELDS}


class GameEngine:
    """Stateful rules engine. It never reads or writes the casino wallet/UI."""

    def __init__(self, seed: int | None = None, state: dict[str, Any] | None = None):
        self.generator = SymbolGenerator(seed)
        self.calculator = WinCalculator()
        self.bonus_active = False
        self.bonus_type = "natural"
        self.bonus_base_bet_cents = 0
        self.bonus_spins_remaining = 0
        self.bonus_spins_granted = 0
        self.bonus_spins_played = 0
        self.bonus_multiplier = 1
        self.bonus_pool_cents = 0
        self.bonus_max_cents = 0
        self.last_bonus_summary: dict[str, Any] | None = None
        self.stats = GameStatistics()
        if state:
            self.load_state(state)

    @staticmethod
    def scatter_award(count: int, bonus: bool = False) -> tuple[int, int]:
        if count < 3:
            return 0, 0
        level = min(6, count)
        if bonus:
            return config.RETRIGGER_BY_SCATTER[level], 0
        return config.BASE_BONUS_BY_SCATTER[level]

    def start_bonus(self, bet_cents: int, spins: int, multiplier: int, kind: str) -> dict[str, Any]:
        if self.bonus_active:
            raise RuntimeError("A bonus is already active")
        self.bonus_active = True
        self.bonus_type = kind
        self.bonus_base_bet_cents = int(bet_cents)
        self.bonus_spins_remaining = min(config.MAX_FREE_SPINS_GRANTED, int(spins))
        self.bonus_spins_granted = self.bonus_spins_remaining
        self.bonus_spins_played = 0
        self.bonus_multiplier = min(config.MAX_MULTIPLIER, int(multiplier))
        self.bonus_pool_cents = 0
        self.bonus_max_cents = int(bet_cents) * config.MAX_WIN_MULTIPLIER
        self.stats.bonus_triggers += 1
        return {"kind": kind, "spins": self.bonus_spins_remaining,
                "multiplier": self.bonus_multiplier, "base_bet_cents": self.bonus_base_bet_cents}

    def start_bonus_buy(self, bet_cents: int, kind: str) -> int:
        if self.bonus_active:
            raise RuntimeError("A bonus is already active")
        if kind not in config.BONUS_BUYS:
            raise ValueError("Unknown Bonus Buy variant")
        variant = config.BONUS_BUYS[kind]
        cost = int(bet_cents) * int(variant["cost_multiplier"])
        self.start_bonus(int(bet_cents), int(variant["spins"]), int(variant["multiplier"]), kind)
        self.stats.bonus_buys += 1
        self.stats.total_staked_cents += cost
        return cost

    @staticmethod
    def _count_scatter(board: list[list[str]]) -> int:
        return sum(symbol == "SCATTER" for reel in board for symbol in reel)

    def _collapse(self, board: list[list[str]], removed: set[tuple[int, int]]) -> list[list[str]]:
        result = []
        for reel in range(config.REELS):
            survivors = [board[reel][row] for row in range(config.ROWS)
                         if (reel, row) not in removed]
            empty = config.ROWS-len(survivors)
            fresh = [self.generator.symbol(reel, bonus=False) for _ in range(empty)]
            result.append(fresh + survivors)
        return result

    def _resolve_board(self, board: list[list[str]], bet_cents: int, *, in_bonus: bool,
                       multiplier: int, pool_so_far: int) -> tuple[list[CascadeResult], int, int, bool, list[list[str]], int]:
        cascades: list[CascadeResult] = []
        exact_total = Fraction(0, 1)
        limit_cents = self.bonus_max_cents if in_bonus else bet_cents * config.MAX_WIN_MULTIPLIER
        max_win = False
        current = [column.copy() for column in board]
        current_multiplier = multiplier
        prior_rounded = 0

        for cascade_index in range(config.MAX_CASCADES + 1):
            wins, raw = self.calculator.calculate(current, bet_cents, multiplier=1)
            if not wins or raw <= 0:
                break
            if in_bonus and cascade_index > 0:
                current_multiplier = min(config.MAX_MULTIPLIER, current_multiplier + 1)
            factor = config.BONUS_PAYOUT_FACTOR if in_bonus else Decimal("1")
            scaled_wins, raw = self.calculator.calculate(
                current, bet_cents, multiplier=current_multiplier, payout_factor=factor)
            remaining = max(0, limit_cents - pool_so_far - round_fraction(exact_total))
            if remaining <= 0:
                max_win = True
                break
            payable = min(raw, Fraction(remaining, 1))
            exact_total += payable
            rounded_total = min(limit_cents-pool_so_far, round_fraction(exact_total))
            payout = max(0, rounded_total-prior_rounded)
            prior_rounded = rounded_total
            removed = {position for win in scaled_wins for position in win.positions}
            board_after = None
            if cascade_index < config.MAX_CASCADES and rounded_total < limit_cents-pool_so_far:
                board_after = self._collapse(current, removed)
            cascades.append(CascadeResult(current, scaled_wins, current_multiplier, payout,
                                          sorted(removed), board_after))
            if raw >= remaining:
                max_win = True
                break
            if board_after is None:
                break
            current = board_after

        payout_cents = min(limit_cents-pool_so_far, round_fraction(exact_total))
        return cascades, payout_cents, current_multiplier, max_win, current, round_fraction(exact_total)

    def play_paid_spin(self, bet_cents: int) -> SpinOutcome:
        if bet_cents <= 0:
            raise ValueError("Bet must be positive")
        if self.bonus_active:
            raise RuntimeError("Use play_free_spin while a bonus is active")
        board = self.generator.board(bonus=False)
        scatter_count = self._count_scatter(board)
        cascades, payout, multiplier_after, max_win, resolved, _ = self._resolve_board(
            board, int(bet_cents), in_bonus=False, multiplier=1, pool_so_far=0)
        bonus_started = None
        if not max_win and scatter_count >= 3:
            spins, multiplier = self.scatter_award(scatter_count, bonus=False)
            bonus_started = self.start_bonus(int(bet_cents), spins, multiplier, "natural")
        self.stats.paid_spins += 1
        self.stats.total_staked_cents += int(bet_cents)
        self.stats.total_paid_cents += payout
        self.stats.paid_wins += int(payout > 0)
        self.stats.largest_win_cents = max(self.stats.largest_win_cents, payout)
        self.stats.max_win_count += int(max_win)
        return SpinOutcome("paid", int(bet_cents), board, resolved, scatter_count,
                           multiplier_before=1, multiplier_after=multiplier_after,
                           cascades=cascades, total_payout_cents=payout,
                           bonus_started=bonus_started, max_win=max_win)

    def _finish_bonus(self, max_win: bool = False) -> dict[str, Any]:
        if not self.bonus_active:
            raise RuntimeError("The current bonus has already been settled")
        summary = {
            "kind": self.bonus_type,
            "base_bet_cents": self.bonus_base_bet_cents,
            "spins_played": self.bonus_spins_played,
            "spins_granted": self.bonus_spins_granted,
            "multiplier": self.bonus_multiplier,
            "payout_cents": self.bonus_pool_cents,
            "max_win": bool(max_win),
        }
        self.last_bonus_summary = summary
        self.stats.bonus_paid_cents += self.bonus_pool_cents
        self.bonus_active = False
        self.bonus_spins_remaining = 0
        return summary

    def play_free_spin(self) -> SpinOutcome:
        if not self.bonus_active or self.bonus_spins_remaining <= 0:
            raise RuntimeError("No free spins are available")
        self.bonus_spins_remaining -= 1
        self.bonus_spins_played += 1
        starting_multiplier = self.bonus_multiplier
        board = self.generator.board(bonus=True)
        scatter_count = self._count_scatter(board)

        rune_positions = []
        rune_values = []
        rune_gain = 0
        for reel in range(config.REELS):
            for row in range(config.ROWS):
                if board[reel][row] == "RUNE":
                    rune_positions.append((reel, row))
                    value = self.generator.rune_value()
                    rune_values.append(value)
                    rune_gain += value
        rune_gain = min(config.RUNE_MAX_PER_SPIN, rune_gain)
        self.bonus_multiplier = min(config.MAX_MULTIPLIER, self.bonus_multiplier + rune_gain)
        for reel, row in rune_positions:
            board[reel][row] = self.generator.symbol(reel, bonus=False)

        retrigger_awarded = 0
        if scatter_count >= 3:
            wanted, _ = self.scatter_award(scatter_count, bonus=True)
            retrigger_awarded = min(wanted, config.MAX_FREE_SPINS_GRANTED-self.bonus_spins_granted)
            self.bonus_spins_remaining += retrigger_awarded
            self.bonus_spins_granted += retrigger_awarded
            if retrigger_awarded:
                self.stats.retrigger_count += 1

        cascades, payout, multiplier_after, max_win, resolved, _ = self._resolve_board(
            board, self.bonus_base_bet_cents, in_bonus=True,
            multiplier=self.bonus_multiplier, pool_so_far=self.bonus_pool_cents)
        self.bonus_multiplier = multiplier_after
        self.bonus_pool_cents = min(self.bonus_max_cents, self.bonus_pool_cents+payout)
        self.stats.free_spins += 1
        self.stats.total_paid_cents += payout
        self.stats.largest_win_cents = max(self.stats.largest_win_cents, payout)
        self.stats.max_win_count += int(max_win)
        self.stats.multiplier_peak_total += self.bonus_multiplier
        self.stats.multiplier_peak_samples += 1

        bonus_finished = False
        summary = None
        if max_win:
            self.bonus_spins_remaining = 0
        if self.bonus_spins_remaining <= 0:
            bonus_finished = True
            summary = self._finish_bonus(max_win=max_win)

        return SpinOutcome("free", self.bonus_base_bet_cents, board if not rune_positions else self._restore_runes(board, rune_positions),
                           resolved, scatter_count, rune_values, rune_positions,
                           starting_multiplier, multiplier_after, cascades, payout,
                           retrigger_awarded=retrigger_awarded,
                           free_spins_remaining=self.bonus_spins_remaining,
                           bonus_finished=bonus_finished,
                           bonus_payout_cents=self.bonus_pool_cents if bonus_finished else 0,
                           bonus_summary=summary, max_win=max_win)

    def _restore_runes(self, converted: list[list[str]], positions: list[tuple[int, int]]) -> list[list[str]]:
        # Preserve the pre-conversion reveal board for the intro animation.
        result = [column.copy() for column in converted]
        for reel, row in positions:
            result[reel][row] = "RUNE"
        return result

    def state(self) -> dict[str, Any]:
        return {
            "bonus_active": self.bonus_active,
            "bonus_type": self.bonus_type,
            "bonus_base_bet_cents": self.bonus_base_bet_cents,
            "bonus_spins_remaining": self.bonus_spins_remaining,
            "bonus_spins_granted": self.bonus_spins_granted,
            "bonus_spins_played": self.bonus_spins_played,
            "bonus_multiplier": self.bonus_multiplier,
            "bonus_pool_cents": self.bonus_pool_cents,
            "bonus_max_cents": self.bonus_max_cents,
            "last_bonus_summary": self.last_bonus_summary,
            "stats": self.stats.to_dict(),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.bonus_active = bool(state.get("bonus_active", False))
        self.bonus_type = str(state.get("bonus_type", "natural"))
        self.bonus_base_bet_cents = int(state.get("bonus_base_bet_cents", 0))
        self.bonus_spins_remaining = int(state.get("bonus_spins_remaining", 0))
        self.bonus_spins_granted = int(state.get("bonus_spins_granted", 0))
        self.bonus_spins_played = int(state.get("bonus_spins_played", 0))
        self.bonus_multiplier = max(1, min(config.MAX_MULTIPLIER, int(state.get("bonus_multiplier", 1))))
        self.bonus_pool_cents = int(state.get("bonus_pool_cents", 0))
        self.bonus_max_cents = int(state.get("bonus_max_cents", 0))
        self.last_bonus_summary = state.get("last_bonus_summary")
        self.stats = GameStatistics(state.get("stats"))
