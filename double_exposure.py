"""Double Exposure blackjack rules using the casino's existing blackjack table UI."""

from __future__ import annotations

import tkinter as tk

from blackjack import BlackjackApp, GOLD, Hand, play_effect
from loading_screen import show_loading_screen

DOUBLE_EXPOSURE_FELT = "#0d3d44"
DOUBLE_EXPOSURE_BORDER = "#39727a"
DOUBLE_EXPOSURE_RULE_TEXT = (
    "BJ 1:1  ·  REMIS DLA KRUPIERA (OPRÓCZ BJ)  ·  PODWÓJ TWARDĄ 9–11  ·  H17"
)


class DoubleExposureApp(BlackjackApp):
    """A separate blackjack table where both dealer cards stay face up."""

    def build_ui(self):
        super().build_ui()
        self.root.title("Double Exposure Blackjack · Stół 21")
        self.table.configure(bg=DOUBLE_EXPOSURE_FELT, highlightbackground=DOUBLE_EXPOSURE_BORDER)
        children = self.root.winfo_children()
        if children:
            for child in children[0].winfo_children():
                if isinstance(child, tk.Label):
                    label = child.cget("text")
                    if "BLACKJACK" in label:
                        child.configure(text="♦  DOUBLE EXPOSURE")
                    elif "TRYB SOLO" in label:
                        child.configure(text="STÓŁ 21   ·   OBIE KARTY KRUPIERA ODKRYTE")
        if len(children) > 3:
            for child in children[3].winfo_children():
                if isinstance(child, tk.Label) and child is not self.status:
                    child.configure(text=DOUBLE_EXPOSURE_RULE_TEXT)

    def show_splash(self):
        self.loading_splash = show_loading_screen(self.root, "double_exposure", duration_ms=1450)

    def start_round(self):
        if self.bet < 1:
            self.message = "Najpierw postaw zakład."
            self.draw()
            return
        active_spots = [(i, wager) for i, wager in enumerate(self.spot_bets) if wager > 0]
        if not active_spots:
            self.message = "Postaw zakład na co najmniej jednym polu."
            self.draw()
            return
        self.last_bet_chips = list(self.bet_chips)
        self.bet = 0
        self.spot_bets = [0] * 5
        self.bet_chips.clear()
        self.hands = [Hand([], wager, spot) for spot, wager in active_spots]
        self.dealer = Hand()
        self.dealer_hidden = False
        self.hand_idx = 0
        self.phase = "animating"
        self.animating = True
        self.rounds += 1
        self.initial_deal = [("player", i) for i in range(len(self.hands))]
        self.initial_deal.append(("dealer", 0))
        self.initial_deal += [("player", i) for i in range(len(self.hands))]
        self.initial_deal.append(("dealer", 0))
        self.save_bankroll()
        self.deal_initial_card(0)

    def can_double(self, hand):
        return bool(
            hand and len(hand.cards) == 2 and not hand.from_split and
            not hand.soft() and 9 <= hand.value() <= 11 and
            self.bankroll >= hand.wager
        )

    def can_split(self, hand):
        if not hand or len(hand.cards) != 2 or hand.split_aces:
            return False
        same_value = self.rank_value(hand.cards[0][0]) == self.rank_value(hand.cards[1][0])
        same_spot_hands = sum(other.spot_index == hand.spot_index for other in self.hands)
        return same_value and same_spot_hands < 4 and self.bankroll >= hand.wager

    def draw(self):
        super().draw()
        if hasattr(self, "table") and self.table.winfo_exists():
            width, height = self.table.winfo_width(), self.table.winfo_height()
            if width >= 100 and height >= 420:
                banner_y = min(184, max(168, height * 0.34))
                self.table.create_text(
                    width / 2, banner_y,
                    text="DOUBLE EXPOSURE   ·   OBIE KARTY KRUPIERA ODKRYTE",
                    fill="#5da3a8", font=("Segoe UI", 8, "bold"), tags="ui",
                )
                if self.dealer.cards and self.dealer.soft() and self.dealer.value() == 17:
                    self.table.create_text(
                        width / 2 + 46, 151, text="SOFT · DOBIERA",
                        fill=GOLD, font=("Segoe UI", 8, "bold"), anchor="w", tags="ui",
                    )
        if not hasattr(self, "buttons"):
            return
        hand = self.hands[self.hand_idx] if self.phase == "playing" and not self.animating else None
        self.buttons["double"].configure(state="normal" if self.can_double(hand) else "disabled")
        self.buttons["split"].configure(state="normal" if self.can_split(hand) else "disabled")

    def action(self, key):
        if self.phase != "playing" or self.animating:
            return super().action(key)
        hand = self.hands[self.hand_idx]
        if key == "double" and not self.can_double(hand):
            self.message = "W Double Exposure możesz podwoić tylko twardą 9, 10 lub 11 przed splitem."
            self.draw()
            return
        if key == "split":
            if self.can_split(hand):
                self.split_current_hand()
            return
        return super().action(key)

    def split_current_hand(self):
        hand = self.hands[self.hand_idx]
        self.bankroll -= hand.wager
        self.save_bankroll()
        first_card, second_card = hand.cards
        first = Hand([first_card], hand.wager, hand.spot_index)
        second = Hand([second_card], hand.wager, hand.spot_index)
        first.from_split = second.from_split = True
        self.hands[self.hand_idx:self.hand_idx + 1] = [first, second]
        self.save_bankroll()
        self.animating = True
        self.animate_card(
            self.card(), "player", self.hand_idx,
            lambda: self.animate_card(self.card(), "player", self.hand_idx + 1,
                                      self.after_split, expected_count=2),
            expected_count=2,
        )
        self.draw()

    def after_split(self):
        self.animating = False
        first, second = self.hands[self.hand_idx:self.hand_idx + 2]
        if first.cards[0][0] == second.cards[0][0] == "A":
            first.done = second.done = True
            first.split_aces = second.split_aces = True
            self.advance_hand()
        elif first.value() == 21:
            self.advance_hand()
        self.draw()

    def finish_round(self):
        if self.phase == "finished":
            return
        self.phase = "animating"
        self.animating = True
        self.dealer_hidden = False
        self.draw()

        def dealer_step():
            dealer_total = self.dealer.value()
            active_non_bj = any(hand.value() <= 21 and not hand.blackjack() for hand in self.hands)
            needs_card = active_non_bj and (
                dealer_total < 17 or (dealer_total == 17 and self.dealer.soft())
            )
            if needs_card:
                self.animate_card(self.card(), "dealer", 0, dealer_step)
            else:
                self.settle_round()

        dealer_step()

    def settle_round(self):
        self.animating = False
        self.phase = "finished"
        dealer_total = self.dealer.value()
        dealer_natural = self.dealer.blackjack()
        messages = []
        net_result = 0
        for index, hand in enumerate(self.hands, 1):
            player_total = hand.value()
            player_natural = hand.blackjack()
            if player_natural and dealer_natural:
                payout = hand.wager
                self.pushes += 1
                outcome = "REMIS · OBA BLACKJACKI"
            elif player_natural:
                payout = hand.wager * 2
                self.wins += 1
                outcome = "BLACKJACK · WYGRANA 1:1"
            elif player_total > 21:
                payout = 0
                self.losses += 1
                outcome = "PRZEGRANA · BUST"
            elif dealer_natural:
                payout = 0
                self.losses += 1
                outcome = "PRZEGRANA · KRUPIER MA BJ"
            elif dealer_total > 21 or player_total > dealer_total:
                payout = hand.wager * 2
                self.wins += 1
                outcome = "WYGRANA 1:1"
            elif player_total == dealer_total:
                payout = 0
                self.losses += 1
                outcome = "PRZEGRANA · REMIS DLA KRUPIERA"
            else:
                payout = 0
                self.losses += 1
                outcome = "PRZEGRANA"
            self.bankroll += round(float(payout), 2)
            net_result += payout - hand.wager
            messages.append(f"Ręka {index}: {outcome}")
        self.message = "   ·   ".join(messages)
        if self.bankroll == 0:
            self.message += "   ·   Budżet wyczerpany."
        self.save_bankroll()
        self.draw()
        if net_result > 0:
            play_effect("win")
            self.show_win_banner(net_result)


if __name__ == "__main__":
    from casino import CasinoApp

    app_root = tk.Tk()
    CasinoApp(app_root)
    app_root.mainloop()
