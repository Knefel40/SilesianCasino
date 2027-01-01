"""Tests for Double Exposure Blackjack rules, lobby wiring, and UI smoke checks."""

from __future__ import annotations

import tkinter as tk
import unittest
from unittest.mock import patch

from blackjack import Hand
from casino import CasinoApp
from double_exposure import DoubleExposureApp
from loading_screen import THEMES, show_loading_screen


class DummyCasino:
    def __init__(self, bankroll: float = 5000.0):
        self.bankroll = bankroll
        self.saved_count = 0
        self.returned_to_lobby = False

    def save_bankroll(self):
        self.saved_count += 1

    def return_to_lobby(self):
        self.returned_to_lobby = True


class DoubleExposureTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.casino = DummyCasino(5000.0)
        with patch("double_exposure.show_loading_screen", return_value=None):
            self.app = DoubleExposureApp(self.root, casino=self.casino)
        # Replace animation with synchronous append for deterministic rule tests.
        self.app.animate_card = self._sync_animate_card

    def tearDown(self):
        try:
            if self.root.winfo_exists():
                self.root.destroy()
        except tk.TclError:
            pass

    def _sync_animate_card(self, card, who, hand_index, callback, expected_count=None):
        if who == "dealer":
            self.app.dealer.cards.append(card)
        else:
            self.app.hands[hand_index].cards.append(card)
        callback()

    def test_start_round_keeps_both_dealer_cards_face_up(self):
        self.app.spot_bets[0] = 100
        self.app.bet = 100
        self.app.bankroll = 4900
        self.app.bet_chips = [(0, 100)]
        self.app.shoe = [("8", "♠"), ("9", "♥"), ("7", "♦"), ("6", "♣")] * 15
        self.app.start_round()
        self.assertFalse(self.app.dealer_hidden)
        self.assertEqual(len(self.app.dealer.cards), 2)
        self.assertEqual(self.app.phase, "playing")

    def test_can_double_only_hard_9_to_11_before_split(self):
        self.assertTrue(self.app.can_double(Hand([("4", "♠"), ("5", "♥")], 100)))
        self.assertTrue(self.app.can_double(Hand([("6", "♠"), ("5", "♥")], 100)))
        self.assertFalse(self.app.can_double(Hand([("4", "♠"), ("4", "♥")], 100)))
        self.assertFalse(self.app.can_double(Hand([("6", "♠"), ("6", "♥")], 100)))
        self.assertFalse(self.app.can_double(Hand([("A", "♠"), ("9", "♥")], 100)))
        split_hand = Hand([("5", "♠"), ("6", "♥")], 100)
        split_hand.from_split = True
        self.assertFalse(self.app.can_double(split_hand))

    def test_can_split_equal_value_tens_and_blocks_split_aces(self):
        ten_jack = Hand([("10", "♠"), ("J", "♦")], 100, spot_index=0)
        self.app.hands = [ten_jack]
        self.assertTrue(self.app.can_split(ten_jack))

        self.app.phase = "playing"
        self.app.hand_idx = 0
        self.app.shoe = [("2", "♠"), ("3", "♥")] * 30
        self.app.action("split")
        self.assertEqual(len(self.app.hands), 2)
        self.assertTrue(all(h.from_split for h in self.app.hands))
        self.assertEqual(self.app.bankroll, 4900)

        aces = Hand([("A", "♠"), ("A", "♥")], 100, spot_index=0)
        aces.split_aces = True
        self.assertFalse(self.app.can_split(aces))

    def test_split_aces_advances_to_second_spot_instead_of_ending_round(self):
        spot1 = Hand([("A", "♠"), ("A", "♥")], 100, spot_index=0)
        spot2 = Hand([("9", "♣"), ("8", "♦")], 100, spot_index=1)
        self.app.hands = [spot1, spot2]
        self.app.dealer = Hand([("10", "♠"), ("6", "♣")])
        self.app.phase = "playing"
        self.app.hand_idx = 0
        self.app.shoe = [("5", "♣"), ("7", "♦")] * 30

        self.app.action("split")
        self.assertEqual(len(self.app.hands), 3)
        self.assertTrue(self.app.hands[0].done)
        self.assertTrue(self.app.hands[1].done)
        self.assertFalse(self.app.hands[2].done)
        self.assertEqual(self.app.phase, "playing")
        self.assertEqual(self.app.hand_idx, 2)

    def test_dealer_hits_soft_17(self):
        self.app.hands = [Hand([("10", "♠"), ("9", "♥")], 100)]
        self.app.dealer = Hand([("A", "♠"), ("6", "♥")])
        self.app.bankroll = 4900
        self.app.phase = "playing"
        self.app.shoe = [("2", "♣")] * 60
        with patch("double_exposure.play_effect"):
            self.app.finish_round()
        self.assertEqual(len(self.app.dealer.cards), 3)
        self.assertEqual(self.app.dealer.value(), 19)
        # Dealer wins tie (19 vs 19)
        self.assertEqual(self.app.bankroll, 4900)
        self.assertEqual(self.app.losses, 1)

    def test_settlement_rules_bj_1_to_1_and_tie_outcomes(self):
        # 1) Player natural BJ vs non-BJ dealer pays 1:1 and does not draw extra dealer cards
        self.app.hands = [Hand([("A", "♠"), ("K", "♥")], 100)]
        self.app.dealer = Hand([("6", "♠"), ("5", "♥")])
        self.app.bankroll = 4900
        self.app.phase = "playing"
        self.app.shoe = [("10", "♣")] * 60
        with patch("double_exposure.play_effect"):
            self.app.finish_round()
        self.assertEqual(len(self.app.dealer.cards), 2)
        self.assertEqual(self.app.bankroll, 5100)
        self.assertEqual(self.app.wins, 1)

        # 2) Natural BJ vs natural BJ is a push
        self.app.hands = [Hand([("A", "♠"), ("Q", "♦")], 100)]
        self.app.dealer = Hand([("A", "♣"), ("10", "♥")])
        self.app.bankroll = 4900
        self.app.phase = "playing"
        with patch("double_exposure.play_effect"):
            self.app.settle_round()
        self.assertEqual(self.app.bankroll, 5000)
        self.assertEqual(self.app.pushes, 1)

        # 3) Non-natural 21 tie loses to dealer
        split_21 = Hand([("A", "♠"), ("10", "♦")], 100)
        split_21.from_split = True
        self.app.hands = [split_21]
        self.app.dealer = Hand([("7", "♣"), ("7", "♥"), ("7", "♠")])
        self.app.bankroll = 4900
        self.app.phase = "playing"
        with patch("double_exposure.play_effect"):
            self.app.settle_round()
        self.assertEqual(self.app.bankroll, 4900)
        self.assertEqual(self.app.losses, 1)

    def test_loading_screen_theme_and_lobby_return(self):
        self.assertIn("double_exposure", THEMES)
        completed = []
        splash = show_loading_screen(
            self.root, "double_exposure", duration_ms=1,
            on_complete=lambda: completed.append(True),
        )
        self.root.update()
        self.root.after(40, self.root.quit)
        self.root.mainloop()
        self.assertTrue(completed)
        if splash.winfo_exists():
            splash.destroy()
        self.app.close_app()
        self.assertTrue(self.casino.returned_to_lobby)

    def test_casino_lobby_registers_double_exposure(self):
        lobby_root = tk.Tk()
        lobby_root.withdraw()
        try:
            with patch("casino.show_loading_screen", return_value=None), \
                 patch.object(CasinoApp, "load_bankroll", return_value=5000.0), \
                 patch.object(CasinoApp, "save_bankroll"):
                casino = CasinoApp(lobby_root)
                self.assertTrue(hasattr(casino, "open_double_exposure"))
                with patch("double_exposure.show_loading_screen", return_value=None):
                    casino.open_double_exposure()
                    self.assertIsNotNone(casino.game_window)
                    casino.game_window.destroy()
        finally:
            if lobby_root.winfo_exists():
                lobby_root.destroy()


if __name__ == "__main__":
    unittest.main()
