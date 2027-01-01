"""Central game math and symbol configuration for The Golden Seam."""

from decimal import Decimal


GAME_NAME = "THE GOLDEN SEAM"
GAME_SUBTITLE = "THE TREASURE BENEATH"
ROWS = 5
REELS = 6
WAYS_MAX = ROWS ** REELS
MAX_CASCADES = 5
MAX_MULTIPLIER = 20
MAX_FREE_SPINS_GRANTED = 40
MAX_WIN_MULTIPLIER = 5000

BET_STEPS_CENTS = [10, 20, 50, 100, 200, 500, 1000, 2500, 5000, 10000]

# Base multipliers from the design brief. The original formula's normalization
# made their raw RTP very low, so the final table is calibrated below from a
# seeded million-spin run. The UI displays only the calibrated, payable table.
BASE_PAYTABLE = {
    "WILD": {3: Decimal("1.50"), 4: Decimal("5"), 5: Decimal("20"), 6: Decimal("100")},
    "CROWN": {3: Decimal("1.00"), 4: Decimal("3.50"), 5: Decimal("15"), 6: Decimal("70")},
    "PICKAXE": {3: Decimal("0.80"), 4: Decimal("3"), 5: Decimal("12"), 6: Decimal("55")},
    "DIAMOND": {3: Decimal("0.70"), 4: Decimal("2.60"), 5: Decimal("10"), 6: Decimal("45")},
    "RUBY": {3: Decimal("0.60"), 4: Decimal("2.20"), 5: Decimal("8"), 6: Decimal("35")},
    "EMERALD": {3: Decimal("0.50"), 4: Decimal("1.80"), 5: Decimal("7"), 6: Decimal("30")},
    "A": {3: Decimal("0.35"), 4: Decimal("1.20"), 5: Decimal("4.50"), 6: Decimal("18")},
    "K": {3: Decimal("0.30"), 4: Decimal("1.00"), 5: Decimal("3.80"), 6: Decimal("15")},
    "Q": {3: Decimal("0.25"), 4: Decimal("0.90"), 5: Decimal("3.20"), 6: Decimal("13")},
    "J": {3: Decimal("0.20"), 4: Decimal("0.75"), 5: Decimal("2.80"), 6: Decimal("11")},
    "TEN": {3: Decimal("0.18"), 4: Decimal("0.65"), 5: Decimal("2.40"), 6: Decimal("9")},
}

PAYOUT_CALIBRATION = Decimal("48.8")
BONUS_PAYOUT_FACTOR = Decimal("1.75")
PAYTABLE = {
    symbol: {columns: payout * PAYOUT_CALIBRATION for columns, payout in pays.items()}
    for symbol, pays in BASE_PAYTABLE.items()
}

SYMBOLS = {
    "CROWN": {"name": "Golden Crown", "short": "CROWN", "glyph": "♛", "color": "#f2ce74", "tier": "premium"},
    "PICKAXE": {"name": "Ancient Pickaxe", "short": "PICKAXE", "glyph": "⚒", "color": "#e8bd62", "tier": "premium"},
    "DIAMOND": {"name": "Diamond", "short": "DIAMOND", "glyph": "◆", "color": "#9ad9ef", "tier": "premium"},
    "RUBY": {"name": "Ruby", "short": "RUBY", "glyph": "♦", "color": "#ee7a73", "tier": "premium"},
    "EMERALD": {"name": "Emerald", "short": "EMERALD", "glyph": "⬟", "color": "#71d0a6", "tier": "premium"},
    "A": {"name": "Ace", "short": "A", "glyph": "A", "color": "#e8e4dc", "tier": "card"},
    "K": {"name": "King", "short": "K", "glyph": "K", "color": "#e8e4dc", "tier": "card"},
    "Q": {"name": "Queen", "short": "Q", "glyph": "Q", "color": "#e8e4dc", "tier": "card"},
    "J": {"name": "Jack", "short": "J", "glyph": "J", "color": "#e8e4dc", "tier": "card"},
    "TEN": {"name": "Ten", "short": "10", "glyph": "10", "color": "#e8e4dc", "tier": "card"},
    "WILD": {"name": "Mine Lamp Wild", "short": "WILD", "glyph": "✦", "color": "#ffe08a", "tier": "wild"},
    "SCATTER": {"name": "Shaft Entrance Scatter", "short": "SCATTER", "glyph": "⌂", "color": "#f6d68b", "tier": "scatter"},
    "RUNE": {"name": "Golden Rune", "short": "RUNE", "glyph": "ᚱ", "color": "#f6d68b", "tier": "rune"},
}

# Each reel has its own distribution. Weights are not probabilities; each
# reel's values are normalized independently by SymbolGenerator.
REEL_WEIGHTS = [
    {"CROWN": 5, "PICKAXE": 7, "DIAMOND": 9, "RUBY": 11, "EMERALD": 13,
     "A": 18, "K": 20, "Q": 22, "J": 24, "TEN": 26, "WILD": 3, "SCATTER": 2},
    {"CROWN": 6, "PICKAXE": 8, "DIAMOND": 10, "RUBY": 12, "EMERALD": 14,
     "A": 19, "K": 21, "Q": 23, "J": 25, "TEN": 27, "WILD": 3, "SCATTER": 2},
    {"CROWN": 6, "PICKAXE": 8, "DIAMOND": 10, "RUBY": 12, "EMERALD": 14,
     "A": 19, "K": 21, "Q": 23, "J": 25, "TEN": 27, "WILD": 3, "SCATTER": 2},
    {"CROWN": 5, "PICKAXE": 7, "DIAMOND": 9, "RUBY": 11, "EMERALD": 13,
     "A": 18, "K": 20, "Q": 22, "J": 24, "TEN": 26, "WILD": 3, "SCATTER": 2},
    {"CROWN": 6, "PICKAXE": 8, "DIAMOND": 10, "RUBY": 12, "EMERALD": 14,
     "A": 19, "K": 21, "Q": 23, "J": 25, "TEN": 27, "WILD": 3, "SCATTER": 2},
    {"CROWN": 5, "PICKAXE": 7, "DIAMOND": 9, "RUBY": 11, "EMERALD": 13,
     "A": 18, "K": 20, "Q": 22, "J": 24, "TEN": 26, "WILD": 3, "SCATTER": 2},
]

RUNE_WEIGHT_PER_REEL = 1.5
RUNE_VALUE_WEIGHTS = {1: 75, 2: 20, 3: 5}
RUNE_MAX_PER_SPIN = 4
BASE_BONUS_BY_SCATTER = {3: (10, 2), 4: (14, 3), 5: (18, 4), 6: (24, 5)}
RETRIGGER_BY_SCATTER = {3: 5, 4: 8, 5: 12, 6: 12}
BONUS_BUYS = {
    "standard": {"label": "STANDARD BONUS", "cost_multiplier": 80, "spins": 10, "multiplier": 2},
    "super": {"label": "SUPER BONUS", "cost_multiplier": 180, "spins": 15, "multiplier": 4},
}

SETTINGS_DEFAULTS = {
    "music_volume": 55,
    "effects_volume": 75,
    "muted": False,
    "turbo": False,
    "reduced_animations": False,
    "animation_speed": 100,
    "auto_free_spins": True,
    "auto_paid_spins": True,
    "bonus_buy_enabled": True,
}
