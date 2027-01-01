"""Tests for Craps rules, payouts, dice animation trajectories, and UI smoke checks."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
import unittest
from unittest.mock import patch

from casino import CasinoApp
from craps import CrapsApp, CrapsEngine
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


class CrapsEngineTests(unittest.TestCase):
    def test_come_out_natural_craps_and_bar_12(self):
        engine = CrapsEngine()

        # Natural 7: Pass wins 1:1, Don't Pass loses
        res7 = engine.resolve_roll({"pass": 10000, "dont_pass": 5000}, d1=3, d2=4)
        self.assertEqual(res7.phase_event, "natural")
        self.assertIsNone(res7.new_point)
        self.assertEqual(res7.payouts_cents["pass"], 20000)
        self.assertEqual(res7.payouts_cents["dont_pass"], 0)

        # Craps 3: Pass loses, Don't Pass wins 1:1
        res3 = engine.resolve_roll({"pass": 10000, "dont_pass": 5000}, d1=1, d2=2)
        self.assertEqual(res3.phase_event, "craps")
        self.assertEqual(res3.payouts_cents["pass"], 0)
        self.assertEqual(res3.payouts_cents["dont_pass"], 10000)

        # Bar 12: Pass loses, Don't Pass pushes (returns stake)
        res12 = engine.resolve_roll({"pass": 10000, "dont_pass": 5000}, d1=6, d2=6)
        self.assertEqual(res12.phase_event, "craps")
        self.assertEqual(res12.payouts_cents["pass"], 0)
        self.assertEqual(res12.payouts_cents["dont_pass"], 5000)
        self.assertEqual(res12.outcomes["dont_pass"], "push")

    def test_point_hit_with_true_pass_odds(self):
        engine = CrapsEngine()
        # Establish Point 6 (4+2)
        r1 = engine.resolve_roll({"pass": 10000, "place_8": 6000}, d1=4, d2=2)
        self.assertEqual(r1.phase_event, "point_set")
        self.assertEqual(engine.point, 6)
        # Place 8 was OFF on come-out and remains on table
        self.assertEqual(r1.outcomes["place_8"], "off")
        self.assertEqual(r1.remaining_bets_cents["place_8"], 6000)

        # Hit Point 6 with 5000 grosze Pass Odds (6:5 => 6000 profit => 11000 gross)
        bets = dict(r1.remaining_bets_cents)
        bets["pass_odds"] = 5000
        r2 = engine.resolve_roll(bets, d1=3, d2=3)
        self.assertEqual(r2.phase_event, "point_hit")
        self.assertIsNone(engine.point)
        self.assertEqual(r2.payouts_cents["pass"], 20000)
        self.assertEqual(r2.payouts_cents["pass_odds"], 11000)
        # Place 8 stays on table untouched
        self.assertEqual(r2.remaining_bets_cents["place_8"], 6000)

    def test_seven_out_with_lay_odds_and_place_bets_swept(self):
        engine = CrapsEngine()
        engine.point = 4
        bets = {
            "pass": 10000,
            "dont_pass": 10000,
            "dont_pass_odds": 10000,  # Point 4 lay odds 1:2 => 5000 profit => 15000 gross
            "place_6": 6000,
            "hard_8": 2500,
        }
        res = engine.resolve_roll(bets, d1=5, d2=2)
        self.assertEqual(res.phase_event, "seven_out")
        self.assertIsNone(engine.point)
        self.assertEqual(res.payouts_cents["dont_pass"], 20000)
        self.assertEqual(res.payouts_cents["dont_pass_odds"], 15000)
        self.assertEqual(res.payouts_cents["pass"], 0)
        self.assertEqual(res.remaining_bets_cents["place_6"], 0)
        self.assertEqual(res.remaining_bets_cents["hard_8"], 0)

    def test_place_bet_and_hardway_win_and_easy_loss(self):
        engine = CrapsEngine()
        engine.point = 9
        bets = {"place_6": 6000, "hard_6": 1000}

        # Roll Hard 6 (3+3): Place 6 pays 7:6 (7000 profit) and stays up; Hard 6 pays 9:1 (9000 profit) and stays up
        r_hard = engine.resolve_roll(bets, d1=3, d2=3)
        self.assertEqual(r_hard.payouts_cents["place_6"], 7000)
        self.assertEqual(r_hard.remaining_bets_cents["place_6"], 6000)
        self.assertEqual(r_hard.payouts_cents["hard_6"], 9000)
        self.assertEqual(r_hard.remaining_bets_cents["hard_6"], 1000)

        # Roll Easy 6 (2+4): Place 6 pays 7000 profit again, Hard 6 loses!
        r_easy = engine.resolve_roll(r_hard.remaining_bets_cents, d1=2, d2=4)
        self.assertEqual(r_easy.payouts_cents["place_6"], 7000)
        self.assertEqual(r_easy.remaining_bets_cents["hard_6"], 0)
        self.assertEqual(r_easy.outcomes["hard_6"], "lose")

    def test_one_roll_bets_field_any7_and_any_craps(self):
        engine = CrapsEngine()

        # Field 12 pays 3:1 (4x gross) + Any Craps pays 7:1 (8x gross)
        r12 = engine.resolve_roll({"field": 1000, "any_craps": 1000, "any_7": 1000}, d1=6, d2=6)
        self.assertEqual(r12.payouts_cents["field"], 4000)
        self.assertEqual(r12.payouts_cents["any_craps"], 8000)
        self.assertEqual(r12.payouts_cents["any_7"], 0)

        # Field 2 pays 2:1 (3x gross)
        r2 = engine.resolve_roll({"field": 1000}, d1=1, d2=1)
        self.assertEqual(r2.payouts_cents["field"], 3000)

        # Any 7 pays 4:1 (5x gross)
        r7 = engine.resolve_roll({"any_7": 1000, "field": 1000}, d1=3, d2=4)
        self.assertEqual(r7.payouts_cents["any_7"], 5000)
        self.assertEqual(r7.payouts_cents["field"], 0)


class CrapsUITests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.casino = DummyCasino(5000.0)
        with patch("craps.show_loading_screen", return_value=None):
            self.app = CrapsApp(self.root, casino=self.casino)
        self.app.sound_enabled = False
        self.app.turbo_enabled = True

    def tearDown(self):
        try:
            if self.root.winfo_exists():
                self.root.destroy()
        except tk.TclError:
            pass

    def test_dice_trajectory_lands_on_final_values(self):
        for turbo in (False, True):
            frames = self.app._build_dice_trajectory(5, 6, turbo=turbo)
            self.assertGreaterEqual(len(frames), 9)
            last = frames[-1]["dice"]
            self.assertEqual((last[0]["val"], last[1]["val"]), (5, 6))
            self.assertEqual(last[0]["z"], 0.0)
            self.assertEqual(last[1]["z"], 0.0)

    def test_betting_contract_lock_odds_unlock_and_safe_close(self):
        # Pass Odds rejected before point is set
        self.assertFalse(self.app.place_chip("pass_odds", 50))
        self.assertTrue(self.app.place_chip("pass", 100))
        self.assertTrue(self.app.place_chip("field", 25))
        self.assertEqual(self.app.bankroll, 4875.0)

        # Roll 8 (5+3): Point becomes 8, Field loses, Pass locks
        self.app.start_roll(forced_dice=(5, 3))
        self.app._finish_roll()
        self.assertEqual(self.app.engine.point, 8)
        self.assertEqual(self.app.bets_cents["field"], 0)
        self.assertEqual(self.app.bets_cents["pass"], 10000)

        # Cannot remove locked Pass bet mid-point, CAN add Pass Odds and Place 6
        self.assertFalse(self.app.remove_spot_bet("pass"))
        self.assertTrue(self.app.place_chip("pass_odds", 50))
        self.assertTrue(self.app.place_chip("place_6", 60))
        self.assertEqual(self.app.bankroll, 4765.0)

        # Clear removes non-locked bets (Pass Odds + Place 6 = 110 zł) while keeping Pass locked
        self.app.handle_action("clear")
        self.assertEqual(self.app.bankroll, 4875.0)
        self.assertEqual(self.app.bets_cents["pass"], 10000)
        self.assertEqual(self.app.bets_cents["pass_odds"], 0)

        # Closing refunds remaining riding bets so player doesn't lose funds on exit
        self.app.close_app()
        self.assertEqual(self.casino.bankroll, 4975.0)
        self.assertTrue(self.casino.returned_to_lobby)

    def test_loading_screen_audio_and_casino_lobby_entry(self):
        self.assertIn("craps", THEMES)
        self.assertTrue((Path(__file__).resolve().parent.parent / "audio" / "dice.wav").exists())

        completed = []
        splash = show_loading_screen(
            self.root, "craps", duration_ms=1,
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
                self.assertTrue(hasattr(casino, "open_craps"))
                with patch("craps.show_loading_screen", return_value=None):
                    casino.open_craps()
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
