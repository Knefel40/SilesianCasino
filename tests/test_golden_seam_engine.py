import unittest

from golden_seam import config
from golden_seam.engine import GameEngine, WinCalculator


def board(fill="TEN"):
    return [[fill for _ in range(config.ROWS)] for _ in range(config.REELS)]


def three_reel_tens():
    grid = board("SCATTER")
    for reel in range(3):
        grid[reel] = ["TEN"]*config.ROWS
    return grid


class GoldenSeamEngineTests(unittest.TestCase):
    def setUp(self):
        self.calculator = WinCalculator()

    def test_six_reel_full_coverage_is_15625_ways(self):
        wins, exact = self.calculator.calculate(board("A"), 100, multiplier=1)
        ace = next(win for win in wins if win.symbol == "A")
        self.assertEqual(ace.ways, 5**6)
        self.assertEqual(ace.columns, 6)
        self.assertEqual(ace.payout_cents, 87840)
        self.assertGreater(exact, 0)

    def test_three_four_and_five_column_payouts_choose_longest_only(self):
        for columns in (3, 4, 5):
            grid = board("TEN")
            for reel in range(columns, config.REELS):
                grid[reel] = ["SCATTER"] * config.ROWS
            wins, _ = self.calculator.calculate(grid, 100)
            ten = next(win for win in wins if win.symbol == "TEN")
            self.assertEqual(ten.columns, columns)
        grid = board("TEN")
        wins, _ = self.calculator.calculate(grid, 100)
        ten_wins = [win for win in wins if win.symbol == "TEN"]
        self.assertEqual(len(ten_wins), 1)
        self.assertEqual(ten_wins[0].columns, 6)

    def test_ways_multiply_counts_across_reels(self):
        grid = board("SCATTER")
        counts = [2, 3, 2, 0, 0, 0]
        for reel, count in enumerate(counts):
            grid[reel] = ["A"]*count + ["SCATTER"]*(config.ROWS-count)
        wins, _ = self.calculator.calculate(grid, 100)
        ace = next(win for win in wins if win.symbol == "A")
        self.assertEqual(ace.ways, 12)

    def test_wild_substitutes_for_multiple_symbols(self):
        grid = board("SCATTER")
        for reel in range(3):
            grid[reel][0] = "A"
            grid[reel][1] = "K"
            grid[reel][2] = "WILD"
        wins, _ = self.calculator.calculate(grid, 100)
        self.assertIn("A", {win.symbol for win in wins})
        self.assertIn("K", {win.symbol for win in wins})
        self.assertIn("WILD", {win.symbol for win in wins})

    def test_no_win_when_second_reel_breaks_match(self):
        grid = board("SCATTER")
        grid[0] = ["A"]*5
        grid[1] = ["K"]*5
        grid[2] = ["A"]*5
        wins, _ = self.calculator.calculate(grid, 100)
        self.assertNotIn("A", {win.symbol for win in wins})

    def test_scatter_awards(self):
        expected = {3: (10, 2), 4: (14, 3), 5: (18, 4), 6: (24, 5)}
        for count, values in expected.items():
            self.assertEqual(GameEngine.scatter_award(count), values)
        self.assertEqual(GameEngine.scatter_award(3, bonus=True), (5, 0))
        self.assertEqual(GameEngine.scatter_award(4, bonus=True), (8, 0))
        self.assertEqual(GameEngine.scatter_award(8, bonus=True), (12, 0))

    def test_bonus_buy_prices_and_initial_values(self):
        engine = GameEngine(seed=1)
        self.assertEqual(engine.start_bonus_buy(500, "standard"), 40000)
        self.assertEqual((engine.bonus_spins_remaining, engine.bonus_multiplier), (10, 2))
        self.assertEqual(engine.stats.total_staked_cents, 40000)
        engine.bonus_active = False
        self.assertEqual(engine.start_bonus_buy(500, "super"), 90000)
        self.assertEqual((engine.bonus_spins_remaining, engine.bonus_multiplier), (15, 4))
        self.assertEqual(engine.stats.total_staked_cents, 130000)

    def test_bonus_state_round_trips(self):
        engine = GameEngine(seed=4)
        engine.start_bonus(500, 10, 2, "natural")
        engine.bonus_multiplier = 9
        engine.bonus_pool_cents = 12345
        restored = GameEngine(seed=5, state=engine.state())
        self.assertTrue(restored.bonus_active)
        self.assertEqual(restored.bonus_multiplier, 9)
        self.assertEqual(restored.bonus_pool_cents, 12345)
        self.assertEqual(restored.bonus_spins_remaining, 10)

    def test_cascades_are_capped_and_multiplier_persists(self):
        engine = GameEngine(seed=5)
        engine.start_bonus(100, 10, 2, "natural")
        grid = three_reel_tens()
        engine._collapse = lambda _board, _removed: three_reel_tens()
        cascades, _payout, multiplier, _max, _resolved, _exact = engine._resolve_board(
            grid, 100, in_bonus=True, multiplier=2, pool_so_far=0)
        self.assertEqual(len(cascades), config.MAX_CASCADES+1)
        self.assertEqual(multiplier, 2+config.MAX_CASCADES)
        self.assertEqual(cascades[1].multiplier, 3)

    def test_multiplier_stops_at_twenty(self):
        engine = GameEngine(seed=6)
        engine.start_bonus(100, 10, 19, "natural")
        engine._collapse = lambda _board, _removed: three_reel_tens()
        _cascades, _payout, multiplier, _max, _resolved, _exact = engine._resolve_board(
            three_reel_tens(), 100, in_bonus=True, multiplier=19, pool_so_far=0)
        self.assertEqual(multiplier, 20)

    def test_bonus_max_win_is_capped_and_ends_feature(self):
        engine = GameEngine(seed=7)
        engine.start_bonus(100, 10, 2, "standard")
        engine.generator.board = lambda bonus=False: board("WILD")
        result = engine.play_free_spin()
        self.assertTrue(result.max_win)
        self.assertTrue(result.bonus_finished)
        self.assertEqual(result.bonus_payout_cents, 100*config.MAX_WIN_MULTIPLIER)

    def test_retrigger_respects_total_granted_limit(self):
        engine = GameEngine(seed=8)
        engine.start_bonus(100, 39, 2, "standard")
        engine.bonus_spins_granted = 39
        grid = board("SCATTER")
        grid[0][0:3] = ["SCATTER"]*3
        engine.generator.board = lambda bonus=False: [column.copy() for column in grid]
        engine.generator.symbol = lambda _reel, bonus=False: "SCATTER"
        result = engine.play_free_spin()
        self.assertEqual(result.retrigger_awarded, 1)
        self.assertEqual(engine.bonus_spins_granted, 40)
        self.assertEqual(engine.bonus_spins_remaining, 39)
        self.assertFalse(result.bonus_finished)

    def test_paid_and_free_spin_events_serialize(self):
        engine = GameEngine(seed=918)
        event = engine.play_paid_spin(500)
        restored = type(event).from_dict(event.to_dict())
        self.assertEqual(restored.initial_board, event.initial_board)
        self.assertEqual(restored.total_payout_cents, event.total_payout_cents)
        self.assertEqual(restored.scatter_count, event.scatter_count)

    def test_multiple_symbols_can_win_on_the_same_board(self):
        grid = board("SCATTER")
        for reel in range(3):
            grid[reel] = ["A", "K", "WILD", "SCATTER", "Q"]
        wins, _ = self.calculator.calculate(grid, 100)
        self.assertTrue({"A", "K", "WILD", "Q"}.issubset({win.symbol for win in wins}))

    def test_cascade_removes_winning_tiles_and_refills_from_top(self):
        engine = GameEngine(seed=9)
        grid = board("SCATTER")
        for reel in range(3):
            grid[reel] = ["TEN"]*5
        replacements = ["A", "K", "Q", "J", "TEN", "CROWN"]
        engine.generator.symbol = lambda reel, bonus=False: replacements[reel]
        cascades, _payout, _multiplier, _max, _resolved, _exact = engine._resolve_board(
            grid, 100, in_bonus=False, multiplier=1, pool_so_far=0)
        self.assertEqual(len(cascades), 1)
        self.assertEqual(len(cascades[0].removed), 15)
        self.assertEqual(cascades[0].board_after[0], ["A"]*5)
        self.assertEqual(cascades[0].board_after[3], ["SCATTER"]*5)

    def test_natural_bonus_initial_awards_for_three_through_six_scatters(self):
        for count, (spins, multiplier) in config.BASE_BONUS_BY_SCATTER.items():
            engine = GameEngine(seed=count)
            grid = [[symbol]*5 for symbol in ("A", "K", "Q", "J", "TEN", "CROWN")]
            for index in range(count):
                reel, row = divmod(index, config.ROWS)
                grid[reel][row] = "SCATTER"
            engine.generator.board = lambda bonus=False, result=grid: [col.copy() for col in result]
            result = engine.play_paid_spin(100)
            self.assertEqual(result.bonus_started["spins"], spins)
            self.assertEqual(result.bonus_started["multiplier"], multiplier)

    def test_rune_values_increase_multiplier_before_the_spin_pays(self):
        for rune_value in (1, 2, 3):
            engine = GameEngine(seed=rune_value)
            engine.start_bonus(100, 10, 3, "natural")
            grid = [[symbol]*5 for symbol in ("A", "K", "Q", "J", "TEN", "CROWN")]
            grid[0][0] = "RUNE"
            engine.generator.board = lambda bonus=False, result=grid: [col.copy() for col in result]
            engine.generator.rune_value = lambda value=rune_value: value
            result = engine.play_free_spin()
            self.assertEqual(result.multiplier_before, 3)
            self.assertEqual(result.multiplier_after, 3+rune_value)
            self.assertEqual(result.rune_values, [rune_value])

    def test_multiple_runes_cap_at_plus_four_and_convert_before_cascades(self):
        engine = GameEngine(seed=10)
        engine.start_bonus(100, 10, 17, "natural")
        grid = [[symbol]*5 for symbol in ("A", "K", "Q", "J", "TEN", "CROWN")]
        rune_positions = [(0, 0), (1, 0), (2, 0), (3, 0)]
        for reel, row in rune_positions:
            grid[reel][row] = "RUNE"
        engine.generator.board = lambda bonus=False, result=grid: [col.copy() for col in result]
        engine.generator.rune_value = lambda: 3
        result = engine.play_free_spin()
        self.assertEqual(len(result.rune_positions), 4)
        self.assertEqual(result.multiplier_after, 20)
        self.assertTrue(all("RUNE" not in col for col in result.resolved_board))

    def test_multiplier_persists_between_free_spins(self):
        engine = GameEngine(seed=11)
        engine.start_bonus(100, 10, 2, "natural")
        grid = [[symbol]*5 for symbol in ("A", "K", "Q", "J", "TEN", "CROWN")]
        grid[0][0] = "RUNE"
        engine.generator.board = lambda bonus=False, result=grid: [col.copy() for col in result]
        engine.generator.rune_value = lambda: 2
        first = engine.play_free_spin()
        second = engine.play_free_spin()
        self.assertEqual(first.multiplier_after, 4)
        self.assertEqual(second.multiplier_before, 4)
        self.assertEqual(second.multiplier_after, 6)

    def test_retrigger_thresholds_three_four_and_five_plus(self):
        for scatter_count, expected in ((3, 5), (4, 8), (5, 12), (6, 12)):
            engine = GameEngine(seed=scatter_count)
            engine.start_bonus(100, 15, 4, "super")
            grid = [[symbol]*5 for symbol in ("A", "K", "Q", "J", "TEN", "CROWN")]
            for index in range(scatter_count):
                reel, row = divmod(index, config.ROWS)
                grid[reel][row] = "SCATTER"
            engine.generator.board = lambda bonus=False, result=grid: [col.copy() for col in result]
            result = engine.play_free_spin()
            self.assertEqual(result.retrigger_awarded, expected)
            self.assertEqual(engine.bonus_spins_remaining, 14+expected)

    def test_paid_and_bought_bonus_share_the_same_free_spin_engine(self):
        engine = GameEngine(seed=13)
        engine.start_bonus_buy(500, "standard")
        self.assertEqual(engine.bonus_type, "standard")
        self.assertTrue(engine.bonus_active)
        self.assertEqual(engine.play_free_spin().kind, "free")

    def test_free_spins_do_not_add_another_stake(self):
        engine = GameEngine(seed=14)
        engine.start_bonus(500, 10, 2, "natural")
        before = engine.stats.total_staked_cents
        engine.play_free_spin()
        self.assertEqual(engine.stats.total_staked_cents, before)

    def test_bonus_settlement_cannot_be_applied_twice(self):
        engine = GameEngine(seed=15)
        engine.start_bonus(100, 10, 2, "standard")
        engine.bonus_pool_cents = 1234
        engine._finish_bonus()
        self.assertEqual(engine.stats.bonus_paid_cents, 1234)
        with self.assertRaises(RuntimeError):
            engine._finish_bonus()
        self.assertEqual(engine.stats.bonus_paid_cents, 1234)

    def test_seeded_generators_reproduce_spin_results(self):
        first, second = GameEngine(seed=1234), GameEngine(seed=1234)
        for _ in range(20):
            self.assertEqual(first.generator.board(), second.generator.board())
            self.assertEqual(first.generator.rune_value(), second.generator.rune_value())

    def test_runes_only_appear_in_bonus_and_match_configured_field_rate(self):
        from golden_seam.engine import SymbolGenerator
        generator = SymbolGenerator(seed=5678)
        self.assertFalse(any(symbol == "RUNE" for _ in range(100)
                             for reel in generator.board(bonus=False) for symbol in reel))
        fields = [symbol for _ in range(2_000)
                  for reel in generator.board(bonus=True) for symbol in reel]
        rate = fields.count("RUNE") / len(fields)
        self.assertGreater(rate, 0.007)
        self.assertLess(rate, 0.010)

    def test_integrated_bonus_scenario_applies_rune_then_cascade_multiplier(self):
        engine = GameEngine(seed=16)
        engine.start_bonus(100, 10, 3, "natural")
        grid = [[symbol]*5 for symbol in ("TEN", "TEN", "TEN", "K", "Q", "J")]
        grid[0][4] = "RUNE"
        engine.generator.board = lambda bonus=False: [column.copy() for column in grid]
        engine.generator.rune_value = lambda: 2
        empty_next = [[symbol]*5 for symbol in ("A", "K", "Q", "J", "TEN", "CROWN")]
        calls = {"count": 0}
        def fixed_cascade(_board, _removed):
            calls["count"] += 1
            return three_reel_tens() if calls["count"] == 1 else [column.copy() for column in empty_next]
        engine._collapse = fixed_cascade
        result = engine.play_free_spin()
        self.assertEqual([cascade.multiplier for cascade in result.cascades], [5, 6])
        self.assertEqual(engine.bonus_multiplier, 6)
        self.assertEqual(engine.bonus_spins_remaining, 9)


if __name__ == "__main__":
    unittest.main()
