"""Pure math simulation and report for The Golden Seam."""

from __future__ import annotations

import argparse
import json
from statistics import mean

from . import config
from .engine import GameEngine


def simulate_base(spins: int = 1_000_000, bet_cents: int = 100, seed: int = 90821) -> dict:
    engine = GameEngine(seed=seed)
    staked = 0
    paid_game = 0
    bonus_paid = 0
    paid_hits = 0
    bonus_count = 0
    bonus_values = []
    bonus_spin_counts = []
    bonus_multipliers = []
    retrigger_bonuses = 0
    max_multiplier_hits = 0
    max_win_hits = 0
    scatters = 0

    for _ in range(spins):
        staked += bet_cents
        outcome = engine.play_paid_spin(bet_cents)
        paid_game += outcome.total_payout_cents
        paid_hits += int(outcome.total_payout_cents > 0)
        scatters += int(outcome.scatter_count >= 3)
        max_win_hits += int(outcome.max_win)
        if outcome.bonus_started:
            bonus_count += 1
            saw_retrigger = False
            last_summary = None
            while engine.bonus_active:
                free = engine.play_free_spin()
                saw_retrigger |= free.retrigger_awarded > 0
                if free.max_win:
                    max_win_hits += 1
                if free.bonus_finished:
                    last_summary = free.bonus_summary
                    bonus_paid += free.bonus_payout_cents
                    bonus_values.append(free.bonus_payout_cents)
                    bonus_spin_counts.append(last_summary["spins_played"])
                    bonus_multipliers.append(last_summary["multiplier"])
                    max_multiplier_hits += int(last_summary["multiplier"] >= config.MAX_MULTIPLIER)
            retrigger_bonuses += int(saw_retrigger)

    total_paid = paid_game + bonus_paid
    return {
        "mode": "base_game",
        "spins": spins,
        "bet_cents": bet_cents,
        "seed": seed,
        "staked_cents": staked,
        "paid_game_cents": paid_game,
        "bonus_paid_cents": bonus_paid,
        "total_paid_cents": total_paid,
        "rtp": total_paid/staked if staked else 0,
        "paid_hit_rate": paid_hits/spins if spins else 0,
        "scatter_bonus_rate": bonus_count/spins if spins else 0,
        "average_bonus_cents": mean(bonus_values) if bonus_values else 0,
        "average_bonus_spins": mean(bonus_spin_counts) if bonus_spin_counts else 0,
        "average_final_multiplier": mean(bonus_multipliers) if bonus_multipliers else 0,
        "retrigger_rate_per_bonus": retrigger_bonuses/bonus_count if bonus_count else 0,
        "max_multiplier_rate_per_bonus": max_multiplier_hits/bonus_count if bonus_count else 0,
        "max_win_hits": max_win_hits,
        "scatter_triggers": scatters,
    }


def simulate_bonus_buys(count: int = 100_000, bet_cents: int = 100, seed: int = 90822) -> dict:
    reports = {}
    for variant_name, variant in config.BONUS_BUYS.items():
        engine = GameEngine(seed=seed + len(variant_name))
        cost = bet_cents * variant["cost_multiplier"]
        total_cost = 0
        total_return = 0
        values = []
        max_hits = 0
        retriggers = 0
        spins = 0
        for _ in range(count):
            if engine.bonus_active:
                raise RuntimeError("The preceding bought bonus did not finish")
            total_cost += cost
            engine.start_bonus(bet_cents, variant["spins"], variant["multiplier"], variant_name)
            retrigger = False
            while engine.bonus_active:
                result = engine.play_free_spin()
                spins += 1
                retrigger |= result.retrigger_awarded > 0
                max_hits += int(result.max_win)
                if result.bonus_finished:
                    total_return += result.bonus_payout_cents
                    values.append(result.bonus_payout_cents)
            retriggers += int(retrigger)
        reports[variant_name] = {
            "count": count,
            "bet_cents": bet_cents,
            "cost_multiplier": variant["cost_multiplier"],
            "total_cost_cents": total_cost,
            "total_return_cents": total_return,
            "rtp": total_return/total_cost if total_cost else 0,
            "average_return_cents": mean(values) if values else 0,
            "average_free_spins_played": spins/count if count else 0,
            "retrigger_rate": retriggers/count if count else 0,
            "max_win_hits": max_hits,
        }
    return reports


def run_report(spins: int = 1_000_000, buy_count: int = 100_000,
               bet_cents: int = 100, seed: int = 90821) -> dict:
    return {
        "base_game": simulate_base(spins=spins, bet_cents=bet_cents, seed=seed),
        "bonus_buys": simulate_bonus_buys(count=buy_count, bet_cents=bet_cents, seed=seed+1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate The Golden Seam math")
    parser.add_argument("--spins", type=int, default=1_000_000)
    parser.add_argument("--buy-count", type=int, default=100_000)
    parser.add_argument("--bet-cents", type=int, default=100)
    parser.add_argument("--seed", type=int, default=90821)
    args = parser.parse_args()
    report = run_report(args.spins, args.buy_count, args.bet_cents, args.seed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
