"""Deterministic-testable Texas Hold'em rules engine, independent of Tk."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
import secrets
from typing import Iterable


RANKS = tuple(range(2, 15))
SUITS = ("♠", "♥", "♦", "♣")
HAND_NAMES = {
    0: "High Card", 1: "One Pair", 2: "Two Pair", 3: "Three of a Kind",
    4: "Straight", 5: "Flush", 6: "Full House", 7: "Four of a Kind",
    8: "Straight Flush", 9: "Royal Flush",
}
RANK_GLYPHS = {11: "J", 12: "Q", 13: "K", 14: "A"}
Card = tuple[int, str]


def card_text(card: Card) -> str:
    rank, suit = card
    return f"{RANK_GLYPHS.get(rank, str(rank))}{suit}"


def fisher_yates(seed: int | None = None) -> list[Card]:
    """Return a shuffled 52-card deck; production uses SystemRandom/CSPRNG."""
    deck = [(rank, suit) for rank in RANKS for suit in SUITS]
    rng = secrets.SystemRandom() if seed is None else __import__("random").Random(seed)
    for index in range(len(deck)-1, 0, -1):
        other = rng.randrange(index+1)
        deck[index], deck[other] = deck[other], deck[index]
    return deck


@dataclass(frozen=True, order=True)
class HandRank:
    score: tuple[int, ...]
    name: str = field(compare=False)
    cards: tuple[Card, ...] = field(compare=False, default=())


def _straight_high(values: Iterable[int]) -> int | None:
    distinct = sorted(set(values), reverse=True)
    if 14 in distinct:
        distinct.append(1)
    for start in range(len(distinct)-4):
        run = distinct[start:start+5]
        if run[0]-run[4] == 4 and len(set(run)) == 5:
            return run[0]
    return None


def evaluate_five(cards: Iterable[Card]) -> HandRank:
    hand = tuple(cards)
    if len(hand) != 5:
        raise ValueError("Exactly five cards are required")
    values = [card[0] for card in hand]
    counts: dict[int, int] = {}
    for rank in values:
        counts[rank] = counts.get(rank, 0)+1
    groups = sorted(((count, rank) for rank, count in counts.items()), reverse=True)
    flush = len({card[1] for card in hand}) == 1
    straight = _straight_high(values)
    if flush and straight == 14 and set(values) == {10, 11, 12, 13, 14}:
        return HandRank((9, 14), HAND_NAMES[9], hand)
    if flush and straight is not None:
        return HandRank((8, straight), HAND_NAMES[8], hand)
    if groups[0][0] == 4:
        quad = groups[0][1]
        kicker = max(rank for rank in values if rank != quad)
        return HandRank((7, quad, kicker), HAND_NAMES[7], hand)
    trips = sorted((rank for rank, count in counts.items() if count == 3), reverse=True)
    pairs = sorted((rank for rank, count in counts.items() if count == 2), reverse=True)
    if trips and (pairs or len(trips) > 1):
        pair = max(pairs + [rank for rank in trips if rank != trips[0]])
        return HandRank((6, trips[0], pair), HAND_NAMES[6], hand)
    if flush:
        return HandRank((5, *sorted(values, reverse=True)), HAND_NAMES[5], hand)
    if straight is not None:
        return HandRank((4, straight), HAND_NAMES[4], hand)
    if trips:
        kickers = sorted((rank for rank in values if rank != trips[0]), reverse=True)
        return HandRank((3, trips[0], *kickers), HAND_NAMES[3], hand)
    if len(pairs) >= 2:
        high, low = pairs[:2]
        kicker = max(rank for rank in values if rank not in (high, low))
        return HandRank((2, high, low, kicker), HAND_NAMES[2], hand)
    if pairs:
        pair = pairs[0]
        kickers = sorted((rank for rank in values if rank != pair), reverse=True)
        return HandRank((1, pair, *kickers), HAND_NAMES[1], hand)
    return HandRank((0, *sorted(values, reverse=True)), HAND_NAMES[0], hand)


def evaluate_best(cards: Iterable[Card]) -> HandRank:
    available = tuple(cards)
    if len(available) < 5 or len(available) > 7:
        raise ValueError("Best-hand evaluation requires five to seven cards")
    return max(evaluate_five(combo) for combo in combinations(available, 5))


@dataclass
class SidePot:
    amount: int
    eligible: tuple[str, ...]
    cap: int


def build_side_pots(contributions: dict[str, int], folded: set[str] | None = None
                    ) -> tuple[list[SidePot], dict[str, int]]:
    """Split committed chips by contribution levels and return uncalled overbets."""
    folded = folded or set()
    levels = sorted({value for value in contributions.values() if value > 0})
    pots: list[SidePot] = []
    refunds: dict[str, int] = {}
    previous = 0
    for level in levels:
        contributors = [pid for pid, total in contributions.items() if total >= level]
        tranche = (level-previous)*len(contributors)
        previous = level
        if not contributors:
            continue
        # A sole non-folded player has no opponent matching this excess.
        if len(contributors) == 1 and contributors[0] not in folded:
            player_id = contributors[0]
            refunds[player_id] = refunds.get(player_id, 0)+tranche
            continue
        eligible = tuple(pid for pid in contributors if pid not in folded)
        if not eligible:
            # Folded contributions remain dead money and flow to the nearest
            # lower live pot; a hand always has a non-folded winner by settlement.
            if pots:
                last = pots[-1]
                pots[-1] = SidePot(last.amount+tranche, last.eligible, last.cap)
            continue
        pots.append(SidePot(tranche, eligible, level))
    return pots, refunds


@dataclass
class Player:
    player_id: str
    name: str
    stack: int
    seat: int
    buy_in: int
    connected: bool = True
    folded: bool = False
    all_in: bool = False
    hole_cards: list[Card] = field(default_factory=list)
    street_bet: int = 0
    committed: int = 0


class PokerError(ValueError):
    pass


class PokerTable:
    """Host-authoritative no-limit Hold'em hand engine."""

    STREETS = ("pre-flop", "flop", "turn", "river")

    def __init__(self, small_blind: int, big_blind: int, max_players: int = 8,
                 turn_seconds: int = 30, seed: int | None = None):
        if small_blind <= 0 or big_blind < small_blind:
            raise ValueError("Blinds must be positive and ordered")
        if not 2 <= max_players <= 8:
            raise ValueError("A Hold'em table supports 2–8 seats")
        self.small_blind, self.big_blind = int(small_blind), int(big_blind)
        self.max_players, self.turn_seconds = max_players, int(turn_seconds)
        self.seed = seed
        self.players: dict[str, Player] = {}
        self.hand_number = 0
        self.button_seat: int | None = None
        self.stage = "waiting"
        self.board: list[Card] = []
        self.pot = 0
        self.current_bet = 0
        self.last_full_raise = self.big_blind
        self.current_player_id: str | None = None
        self.pending: set[str] = set()
        self.acted_since_full_raise: set[str] = set()
        self.deck: list[Card] = []
        self.history: list[dict] = []
        self.last_result: dict | None = None
        self.events: list[dict] = []
        self._rng_counter = 0

    def add_player(self, player_id: str, name: str, stack: int, buy_in: int,
                   seat: int | None = None) -> Player:
        if self.stage not in ("waiting", "complete"):
            raise PokerError("Players can take a seat between hands")
        if player_id in self.players:
            raise PokerError("Player is already seated")
        if len(self.players) >= self.max_players:
            raise PokerError("Table is full")
        if stack <= 0 or stack != buy_in:
            raise PokerError("Stack must match the paid buy-in")
        occupied = {player.seat for player in self.players.values()}
        if seat is None:
            seat = next((index for index in range(self.max_players) if index not in occupied), None)
        if seat is None or not 0 <= seat < self.max_players or seat in occupied:
            raise PokerError("Requested seat is unavailable")
        player = Player(player_id, name.strip()[:24] or "Gracz", int(stack), seat, int(buy_in))
        self.players[player_id] = player
        self.events.append({"type": "player_joined", "player_id": player_id, "name": player.name})
        return player

    def remove_player(self, player_id: str) -> int:
        if self.stage not in ("waiting", "complete"):
            raise PokerError("Finish or fold the active hand before leaving")
        player = self.players.pop(player_id)
        self.events.append({"type": "player_left", "player_id": player_id})
        return player.stack

    def rebuy(self, player_id: str, amount: int, maximum_stack: int) -> int:
        if self.stage not in ("waiting", "complete"):
            raise PokerError("Rebuy jest dostępny pomiędzy rozdaniami")
        player = self.players[player_id]
        if amount <= 0 or player.stack+amount > maximum_stack:
            raise PokerError("Rebuy przekracza dozwolony stack")
        player.stack += int(amount)
        player.buy_in += int(amount)
        player.folded = False
        self.events.append({"type": "rebuy", "player_id": player_id, "amount": int(amount)})
        return player.stack

    def start_hand(self) -> None:
        if self.stage not in ("waiting", "complete"):
            raise PokerError("A hand is already running")
        active = sorted((player for player in self.players.values() if player.stack > 0 and player.connected),
                        key=lambda player: player.seat)
        if len(active) < 2:
            raise PokerError("At least two funded players are required")
        self.hand_number += 1
        active_seats = {player.seat for player in active}
        if self.button_seat is None:
            self.button_seat = active[0].seat
        else:
            self.button_seat = self._next_seat(self.button_seat, active_seats)
        self.board = []
        self.pot = self.current_bet = 0
        self.last_full_raise = self.big_blind
        self.last_result = None
        self.deck = fisher_yates(self.seed+self._rng_counter if self.seed is not None else None)
        self._rng_counter += 1
        self.pending = set()
        self.acted_since_full_raise = set()
        for player in self.players.values():
            player.folded = player.stack <= 0 or not player.connected
            player.all_in = False
            player.hole_cards.clear()
            player.street_bet = player.committed = 0
        order = self._clockwise_ids(start_after=self.button_seat, eligible=active_seats)
        for _ in range(2):
            for player_id in order:
                self.players[player_id].hole_cards.append(self._draw())
        if len(active) == 2:
            small_id = next(player.player_id for player in active if player.seat == self.button_seat)
            big_id = self._next_id(small_id, active_seats)
        else:
            small_id = self._next_player_after_seat(self.button_seat, {p.player_id for p in active})
            big_id = self._next_id(small_id, active_seats)
        self._post_blind(small_id, self.small_blind)
        self._post_blind(big_id, self.big_blind)
        self.current_bet = max(player.street_bet for player in self.players.values())
        self.stage = "pre-flop"
        self.pending = {player.player_id for player in active if not player.all_in}
        self.current_player_id = self._next_id(big_id, active_seats, self.pending)
        self.events.append({"type": "hand_started", "hand": self.hand_number,
                            "button": self.button_seat, "small_blind": small_id,
                            "big_blind": big_id})
        if self.current_player_id is None:
            self._advance_round()

    def legal_actions(self, player_id: str) -> dict:
        if player_id != self.current_player_id or self.stage not in self.STREETS:
            return {"can_act": False, "to_call": 0}
        player = self.players[player_id]
        to_call = max(0, self.current_bet-player.street_bet)
        max_to = player.street_bet+player.stack
        can_raise = player_id not in self.acted_since_full_raise
        if self.current_bet == 0:
            min_raise_to = self.big_blind
        else:
            min_raise_to = self.current_bet+self.last_full_raise
        return {
            "can_act": True,
            "to_call": min(to_call, player.stack),
            "can_check": to_call == 0,
            "can_call": to_call > 0 and player.stack > 0,
            "can_raise": can_raise and player.stack > to_call,
            "min_raise_to": min_raise_to,
            "max_raise_to": max_to,
            "can_all_in": player.stack > 0,
        }

    def act(self, player_id: str, action: str, amount: int | None = None) -> dict | None:
        if player_id != self.current_player_id:
            raise PokerError("It's not this player's turn")
        if self.stage not in self.STREETS:
            raise PokerError("There is no active betting round")
        player = self.players[player_id]
        action = action.lower()
        old_bet = self.current_bet
        full_raise = False
        if action == "fold":
            player.folded = True
        elif action == "check":
            if self.current_bet != player.street_bet:
                raise PokerError("Cannot check while facing a bet")
        elif action == "call":
            owed = max(0, self.current_bet-player.street_bet)
            if owed == 0:
                raise PokerError("Nothing to call; check instead")
            self._contribute(player, min(owed, player.stack))
        elif action in ("bet", "raise", "all_in"):
            if action == "bet" and self.current_bet != 0:
                raise PokerError("Use raise while facing a bet")
            if action == "raise" and self.current_bet == 0:
                raise PokerError("Use bet when no wager is open")
            if action == "raise" and player_id in self.acted_since_full_raise:
                raise PokerError("A short all-in did not reopen raising")
            target = player.street_bet+player.stack if action == "all_in" else int(amount or 0)
            if target <= player.street_bet or target > player.street_bet+player.stack:
                raise PokerError("Bet amount is outside this player's stack")
            raise_size = target-self.current_bet
            if target <= self.current_bet:
                if action != "all_in":
                    raise PokerError("A raise must exceed the current bet")
                self._contribute(player, target-player.street_bet)
            else:
                minimum = self.big_blind if self.current_bet == 0 else self.last_full_raise
                if raise_size < minimum and target != player.street_bet+player.stack:
                    raise PokerError("Raise is below the minimum")
                full_raise = raise_size >= minimum
                self._contribute(player, target-player.street_bet)
                self.current_bet = target
                if full_raise:
                    self.last_full_raise = raise_size
        else:
            raise PokerError("Unknown poker action")

        if player.stack == 0:
            player.all_in = True
        self.events.append({"type": "action", "hand": self.hand_number,
                            "player_id": player_id, "action": action,
                            "amount": player.street_bet, "stage": self.stage})
        if full_raise:
            self.acted_since_full_raise = {player_id}
            self.pending = {other.player_id for other in self.players.values()
                            if other.player_id != player_id and not other.folded and not other.all_in}
        else:
            self.acted_since_full_raise.add(player_id)
            self.pending.discard(player_id)
            if self.current_bet > old_bet:
                self.pending = {other.player_id for other in self.players.values()
                                if other.player_id != player_id and not other.folded and not other.all_in
                                and other.street_bet < self.current_bet}
        return self._continue_after_action(player_id)

    def _continue_after_action(self, last_actor: str) -> dict | None:
        live = [player for player in self.players.values() if not player.folded]
        if len(live) == 1:
            return self._award_uncontested(live[0])
        active_seats = {player.seat for player in live if not player.all_in}
        if self.pending:
            self.current_player_id = self._next_id(last_actor, active_seats, self.pending)
            if self.current_player_id is not None:
                return None
        self._advance_round()
        return self.last_result

    def _advance_round(self) -> None:
        if self.stage == "pre-flop":
            self._draw()  # burn
            self.board.extend((self._draw(), self._draw(), self._draw()))
            self.stage = "flop"
        elif self.stage == "flop":
            self._draw()
            self.board.append(self._draw())
            self.stage = "turn"
        elif self.stage == "turn":
            self._draw()
            self.board.append(self._draw())
            self.stage = "river"
        elif self.stage == "river":
            self._showdown()
            return
        else:
            raise PokerError("Cannot advance a completed hand")
        self.current_bet = 0
        self.last_full_raise = self.big_blind
        for player in self.players.values():
            player.street_bet = 0
        self.pending = {player.player_id for player in self.players.values()
                        if not player.folded and not player.all_in}
        self.acted_since_full_raise.clear()
        self.current_player_id = self._next_player_after_seat(self.button_seat, self.pending)
        self.events.append({"type": "board", "stage": self.stage,
                            "cards": [card_text(card) for card in self.board]})
        if not self.pending:
            self._advance_round()

    def _showdown(self) -> dict:
        folded = {player.player_id for player in self.players.values() if player.folded}
        contributions = {player.player_id: player.committed for player in self.players.values()}
        pots, refunds = build_side_pots(contributions, folded)
        for player_id, refund in refunds.items():
            self.players[player_id].stack += refund
            self.players[player_id].committed -= refund
        ranks = {player.player_id: evaluate_best(player.hole_cards+self.board)
                 for player in self.players.values() if not player.folded}
        payouts: dict[str, int] = {}
        resolved_pots = []
        for side_pot in pots:
            eligible = [pid for pid in side_pot.eligible if pid in ranks]
            if not eligible:
                continue
            best = max(ranks[pid] for pid in eligible)
            winners = [pid for pid in eligible if ranks[pid] == best]
            share, remainder = divmod(side_pot.amount, len(winners))
            for winner in winners:
                payouts[winner] = payouts.get(winner, 0)+share
            for winner in self._odd_chip_order(winners)[:remainder]:
                payouts[winner] = payouts.get(winner, 0)+1
            resolved_pots.append({"amount": side_pot.amount, "winners": winners,
                                  "eligible": list(side_pot.eligible),
                                  "hand": ranks[winners[0]].name})
        for player_id, value in payouts.items():
            self.players[player_id].stack += value
        self.pot = 0
        self.stage = "complete"
        self.current_player_id = None
        result = {"hand": self.hand_number, "board": [card_text(card) for card in self.board],
                  "payouts": payouts, "pots": resolved_pots,
                  "showdown": True,
                  "hands": {pid: {"rank": rank.name, "score": rank.score,
                                  "cards": [card_text(card) for card in rank.cards]}
                            for pid, rank in ranks.items()}}
        self.last_result = result
        self.history.insert(0, result)
        self.history = self.history[:20]
        self.events.append({"type": "showdown", "result": result})
        return result

    def _award_uncontested(self, winner: Player) -> dict:
        amount = sum(player.committed for player in self.players.values())
        winner.stack += amount
        for player in self.players.values():
            player.committed = player.street_bet = 0
        self.pot = 0
        self.stage = "complete"
        self.current_player_id = None
        result = {"hand": self.hand_number, "board": [card_text(card) for card in self.board],
                  "payouts": {winner.player_id: amount},
                  "showdown": False,
                  "pots": [{"amount": amount, "winners": [winner.player_id],
                            "eligible": [winner.player_id], "hand": "Uncontested"}],
                  "hands": {}}
        self.last_result = result
        self.history.insert(0, result)
        self.history = self.history[:20]
        self.events.append({"type": "uncontested", "result": result})
        return result

    def _post_blind(self, player_id: str, amount: int) -> None:
        player = self.players[player_id]
        self._contribute(player, min(amount, player.stack))

    def _contribute(self, player: Player, amount: int) -> None:
        if amount < 0 or amount > player.stack:
            raise PokerError("Bet exceeds the player's stack")
        player.stack -= amount
        player.street_bet += amount
        player.committed += amount
        self.pot += amount
        if player.stack == 0:
            player.all_in = True

    def _draw(self) -> Card:
        return self.deck.pop()

    def _clockwise_ids(self, start_after: int, eligible: set[int] | None = None) -> list[str]:
        eligible = eligible if eligible is not None else {p.seat for p in self.players.values()}
        result = []
        for offset in range(1, self.max_players+1):
            seat = (start_after+offset) % self.max_players
            if seat in eligible:
                player = next((p for p in self.players.values() if p.seat == seat), None)
                if player:
                    result.append(player.player_id)
        return result

    def _next_seat(self, current: int, eligible: set[int]) -> int:
        return next((current+offset) % self.max_players
                    for offset in range(1, self.max_players+1)
                    if (current+offset) % self.max_players in eligible)

    def _next_player_after_seat(self, seat: int, eligible: set[str]) -> str | None:
        ordered = self._clockwise_ids(seat)
        return next((pid for pid in ordered if pid in eligible), None)

    def _next_id(self, current_id: str, eligible_seats: set[int], allowed: set[str] | None = None) -> str | None:
        ordered = self._clockwise_ids(self.players[current_id].seat, eligible_seats)
        return next((pid for pid in ordered if allowed is None or pid in allowed), None)

    def _odd_chip_order(self, winners: list[str]) -> list[str]:
        after_button = self._clockwise_ids(self.button_seat or 0)
        return [pid for pid in after_button if pid in winners]

    def public_state(self, viewer_id: str | None = None) -> dict:
        return {
            "hand": self.hand_number, "stage": self.stage,
            "board": [card_text(card) for card in self.board],
            "pot": self.pot, "current_bet": self.current_bet,
            "current_player_id": self.current_player_id,
            "button_seat": self.button_seat, "small_blind": self.small_blind,
            "big_blind": self.big_blind, "turn_seconds": self.turn_seconds,
            "players": [{"player_id": p.player_id, "name": p.name, "seat": p.seat,
                         "stack": p.stack, "street_bet": p.street_bet,
                         "folded": p.folded, "all_in": p.all_in,
                         "connected": p.connected,
                         "cards": ([card_text(card) for card in p.hole_cards]
                                   if p.player_id == viewer_id or
                                   (self.stage == "complete" and self.last_result and
                                    self.last_result.get("showdown") and not p.folded) else None)}
                        for p in sorted(self.players.values(), key=lambda item: item.seat)],
            "legal_actions": self.legal_actions(viewer_id) if viewer_id else {"can_act": False},
            "last_result": self.last_result,
            "history": self.history[:10],
        }

