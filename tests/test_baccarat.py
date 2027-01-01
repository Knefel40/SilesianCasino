"""Tests for Baccarat (Punto Banco) rules, payouts, roadmap, and UI smoke checks."""

from __future__ import annotations

import tkinter as tk
import unittest
from unittest.mock import patch

from baccarat import (
    BaccaratApp,
    BaccaratEngine,
    CUT_CARD_THRESHOLD,
    banker_should_draw,
    card_points,
    hand_total,
    is_pair,
)
from casino import CasinoApp
from loading_screen import THEMES, show_loading_screen


class DummyCasino:
    def __init__(self, bankroll: float = 5000.0):
        self.bankroll = bankroll
        self.saved_games: dict = {}
        self.saved_count = 0
        self.returned_to_lobby = False

    def load_game_state(self, game_id, default=None):
        return self.saved_games.get(game_id, default)

    def save_game_state(self, game_id, state):
        self.saved_games[game_id] = state
        self.save_bankroll()

    def save_bankroll(self):
        self.saved_count += 1

    def refresh_wallet(self):
        pass

    def return_to_lobby(self):
        self.returned_to_lobby = True


class BaccaratEngineTests(unittest.TestCase):
    def test_card_points_and_hand_total(self):
        self.assertEqual(card_points(("A", "♠")), 1)
        self.assertEqual(card_points(("9", "♥")), 9)
        for face in ("10", "J", "Q", "K"):
            self.assertEqual(card_points((face, "♦")), 0)
        self.assertEqual(hand_total([("7", "♠"), ("8", "♥")]), 5)
        self.assertEqual(hand_total([("K", "♠"), ("9", "♣")]), 9)
        self.assertTrue(is_pair([("Q", "♠"), ("Q", "♦")]))
        self.assertFalse(is_pair([("10", "♠"), ("Q", "♦")]))

    def test_official_banker_third_card_tableau(self):
        # When Player stood (player_third_value is None): Banker draws 0-5, stands 6-7
        for b in range(8):
            self.assertEqual(banker_should_draw(b, None), b <= 5)

        expected = {
            0: set(range(10)),
            1: set(range(10)),
            2: set(range(10)),
            3: {0, 1, 2, 3, 4, 5, 6, 7, 9},
            4: {2, 3, 4, 5, 6, 7},
            5: {4, 5, 6, 7},
            6: {6, 7},
            7: set(),
        }
        for banker_total, draw_on in expected.items():
            for p3 in range(10):
                self.assertEqual(
                    banker_should_draw(banker_total, p3),
                    p3 in draw_on,
                    msg=f"Mismatch for banker={banker_total}, p3={p3}",
                )

    def test_natural_stops_third_cards(self):
        engine = BaccaratEngine()
        # Shoe pops from the end: p1, b1, p2, b2
        filler = [("2", "♣")] * 40
        engine.shoe = filler + [("3", "♥"), ("4", "♠"), ("2", "♦"), ("5", "♠")]
        # p1=5, b1=2, p2=4 -> player natural 9; b2=3 -> banker 5 (no draw!)
        rnd = engine.play_round({"player": 10000})
        self.assertTrue(rnd.natural)
        self.assertEqual(len(rnd.player_cards), 2)
        self.assertEqual(len(rnd.banker_cards), 2)
        self.assertEqual(rnd.player_total, 9)
        self.assertEqual(rnd.banker_total, 5)
        self.assertEqual(rnd.winner, "player")
        self.assertEqual(rnd.total_return_cents, 20000)

    def test_player_and_banker_draw_sequence(self):
        engine = BaccaratEngine()
        filler = [("2", "♣")] * 40
        # Pop order: p1=2, b1=2, p2=3 (P=5 -> draws), b2=3 (B=5), p3=4 (P=9), b3=3 (B draws on p3=4 -> B=8)
        engine.shoe = filler + [
            ("3", "♦"),  # b3
            ("4", "♣"),  # p3
            ("3", "♥"),  # b2
            ("3", "♠"),  # p2
            ("2", "♥"),  # b1
            ("2", "♠"),  # p1
        ]
        rnd = engine.play_round({"player": 5000, "banker": 5000})
        self.assertFalse(rnd.natural)
        self.assertEqual(len(rnd.player_cards), 3)
        self.assertEqual(len(rnd.banker_cards), 3)
        self.assertEqual(rnd.player_total, 9)
        self.assertEqual(rnd.banker_total, 8)
        self.assertEqual(rnd.winner, "player")
        self.assertEqual(rnd.spot_returns_cents["player"], 10000)
        self.assertEqual(rnd.spot_returns_cents["banker"], 0)

    def test_banker_commission_and_tie_push_and_pairs(self):
        # Banker win on 5 zł (500 grosze): 1.95 * 500 = 975 grosze (9,75 zł)
        returns = BaccaratEngine.settle_bets(
            {"banker": 500, "player": 500, "banker_pair": 1000},
            winner="banker",
            player_pair=False,
            banker_pair=True,
        )
        self.assertEqual(returns["banker"], 975)
        self.assertEqual(returns["player"], 0)
        self.assertEqual(returns["banker_pair"], 12000)

        # Tie pushes Player & Banker bets, pays Tie 8:1 (9x gross), pays Player Pair 11:1 (12x gross)
        tie_returns = BaccaratEngine.settle_bets(
            {"player": 2500, "banker": 5000, "tie": 1000, "player_pair": 1000},
            winner="tie",
            player_pair=True,
            banker_pair=False,
        )
        self.assertEqual(tie_returns["player"], 2500)
        self.assertEqual(tie_returns["banker"], 5000)
        self.assertEqual(tie_returns["tie"], 9000)
        self.assertEqual(tie_returns["player_pair"], 12000)

    def test_shoe_reshuffles_below_cut_card(self):
        engine = BaccaratEngine()
        engine.shoe = [("A", "♠")] * (CUT_CARD_THRESHOLD - 1)
        rnd = engine.play_round({"player": 1000})
        self.assertTrue(rnd.reshuffled)
        self.assertGreater(engine.cards_remaining, 400)


class BaccaratUITests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.casino = DummyCasino(5000.0)
        with patch("baccarat.show_loading_screen", return_value=None):
            self.app = BaccaratApp(self.root, casino=self.casino)
        self.app.sound_enabled = False
        self.app.turbo_enabled = True

    def tearDown(self):
        try:
            if self.root.winfo_exists():
                self.root.destroy()
        except tk.TclError:
            pass

    def test_betting_controls_undo_double_clear_and_refund_on_close(self):
        self.assertTrue(self.app.place_chip("player", 50))
        self.assertTrue(self.app.place_chip("tie", 25))
        self.assertEqual(self.app.total_bet, 75)
        self.assertEqual(self.app.bankroll, 4925.0)

        self.app.handle_action("double_bets")
        self.assertEqual(self.app.total_bet, 150)
        self.assertEqual(self.app.bankroll, 4850.0)

        self.app.handle_action("undo")
        self.assertEqual(self.app.total_bet, 125)
        self.assertEqual(self.app.bankroll, 4875.0)

        self.app.handle_action("clear")
        self.assertEqual(self.app.total_bet, 0)
        self.assertEqual(self.app.bankroll, 5000.0)

        # Unplayed chip is refunded when closing during betting
        self.app.place_chip("banker", 100)
        self.assertEqual(self.app.bankroll, 4900.0)
        self.app.close_app()
        self.assertEqual(self.casino.bankroll, 5000.0)
        self.assertTrue(self.casino.returned_to_lobby)

    def test_full_turbo_round_and_rebet_and_mid_deal_close(self):
        filler = [("2", "♣")] * 40
        # Player natural 9 vs Banker 5 -> Player wins 1:1
        self.app.engine.shoe = filler + [("3", "♥"), ("4", "♠"), ("2", "♦"), ("5", "♠")]
        self.app.place_chip("player", 100)
        self.app.start_round()
        self.app._finish_round()  # Complete deterministically
        self.assertEqual(self.app.phase, "finished")
        self.assertEqual(self.app.bankroll, 5100.0)
        self.assertEqual(self.app.stats["rounds"], 1)
        self.assertEqual(self.app.stats["player_wins"], 1)
        self.assertEqual(len(self.app.history), 1)

        # Rebet restores 100 zł on Player and starts a new round; closing mid-deal settles it safely
        self.app.engine.shoe = filler + [("3", "♥"), ("4", "♠"), ("2", "♦"), ("5", "♠")]
        self.app.apply_rebet(deal_now=True)
        self.assertEqual(self.app.phase, "dealing")
        self.app.close_app()
        self.assertEqual(self.casino.bankroll, 5200.0)

    def test_loading_screen_and_casino_lobby_entry(self):
        self.assertIn("baccarat", THEMES)
        completed = []
        splash = show_loading_screen(
            self.root, "baccarat", duration_ms=1,
            on_complete=lambda: completed.append(True),
        )
        self.root.update()
        self.root.after(40, self.root.quit)
        self.root.mainloop()
        self.assertTrue(completed)
        if splash.winfo_exists():
            splash.destroy()

        lobby_root = tk.Tk()
        lobby_root.withdraw()
        try:
            with patch("casino.show_loading_screen", return_value=None), \
                 patch.object(CasinoApp, "load_bankroll", return_value=5000.0), \
                 patch.object(CasinoApp, "save_bankroll"):
                casino = CasinoApp(lobby_root)
                self.assertTrue(hasattr(casino, "open_baccarat"))
                with patch("baccarat.show_loading_screen", return_value=None):
                    casino.open_baccarat()
                    self.assertIsNotNone(casino.game_window)
                    casino.game_window.destroy()
        finally:
            try:
                if lobby_root.winfo_exists():
                    lobby_root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
