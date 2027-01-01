import json
import math
import random
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

from blackjack import BG, FELT, GOLD, MUTED, RED, WHITE, CHIPS, BlackjackApp, format_amount
from audio_effects import play_effect
from loading_screen import show_loading_screen


BLACK = "#17231f"
ROULETTE_RED = "#b63843"
ROULETTE_GREEN = "#21845b"
RED_NUMBERS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
EUROPEAN_WHEEL = [0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8,
                  23, 10, 5, 24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12,
                  35, 3, 26]


class CasinoApp:
    def __init__(self, root):
        self.root = root
        self.initial_bankroll = 5000
        self.saved_games = {}
        self.bankroll = self.load_bankroll()
        self.game_window = None
        self.root.title("Stół 21 · Kasyno")
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        window_width = min(1200, max(720, screen_width-60))
        window_height = min(900, max(500, screen_height-80))
        self.root.geometry(f"{window_width}x{window_height}")
        self.root.minsize(min(760, window_width), min(520, window_height))
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.close_app)
        self.show_lobby()

    @staticmethod
    def save_path():
        return BlackjackApp.save_path()

    def load_bankroll(self):
        try:
            data = json.loads(self.save_path().read_text(encoding="utf-8"))
            self.saved_games = data.get("games", {}) if isinstance(data, dict) else {}
            return max(0, round(float(data.get("bankroll", self.initial_bankroll)), 2))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return self.initial_bankroll

    def save_bankroll(self):
        path = self.save_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"bankroll": max(0, round(float(self.bankroll), 2)),
                                    "games": self.saved_games}, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)

    def load_game_state(self, game_id, default=None):
        return self.saved_games.get(game_id, default)

    def save_game_state(self, game_id, state):
        self.saved_games[game_id] = state
        self.save_bankroll()

    def show_lobby(self):
        for child in self.root.winfo_children():
            child.destroy()
        self.root.deiconify()
        self.root.title("Stół 21 · Silesian Casino")
        self.root.configure(bg="#080f1c")
        page = tk.Frame(self.root, bg="#080f1c")
        page.pack(fill="both", expand=True)

        header = tk.Frame(page, bg="#080f1c")
        header.pack(fill="x", padx=28, pady=(18, 12))
        brand = tk.Frame(header, bg="#080f1c")
        brand.pack(side="left")
        logo = tk.Label(brand, text="♠", bg="#13243a", fg=GOLD,
                        font=("Segoe UI Symbol", 20, "bold"), width=2, height=1)
        logo.pack(side="left", padx=(0, 11))
        brand_copy = tk.Frame(brand, bg="#080f1c")
        brand_copy.pack(side="left")
        tk.Label(brand_copy, text="STÓŁ 21", bg="#080f1c", fg=WHITE,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(brand_copy, text="SILESIAN CASINO  ·  GAME LOUNGE", bg="#080f1c", fg="#7f93ae",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(1, 0))

        wallet = tk.Frame(header, bg="#111c2c", highlightbackground="#26364b", highlightthickness=1)
        wallet.pack(side="right")
        wallet_copy = tk.Frame(wallet, bg="#111c2c")
        wallet_copy.pack(side="left", padx=(15, 17), pady=8)
        tk.Label(wallet_copy, text="WSPÓLNY PORTFEL", bg="#111c2c", fg="#8293a8",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.wallet_label = tk.Label(wallet_copy, text="", bg="#111c2c", fg=GOLD,
                                     font=("Segoe UI", 16, "bold"))
        self.wallet_label.pack(anchor="w", pady=(2, 0))
        tk.Label(wallet, text="PLN", bg="#1a2c3b", fg="#91d4bf",
                 font=("Segoe UI", 8, "bold"), padx=10, pady=8).pack(side="right", padx=(0, 7), pady=7)

        hero = tk.Frame(page, bg="#080f1c")
        hero.pack(fill="x", padx=30, pady=(8, 15))
        eyebrow = tk.Frame(hero, bg="#080f1c")
        eyebrow.pack(anchor="w", pady=(0, 5))
        tk.Label(eyebrow, text="●", bg="#080f1c", fg="#71d5ae",
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 7))
        tk.Label(eyebrow, text="KASYNO DOMOWE  /  WYBIERZ STÓŁ", bg="#080f1c", fg="#8ca0ba",
                 font=("Segoe UI", 8, "bold")).pack(side="left")
        tk.Label(hero, text="Wybierz swoją grę", bg="#080f1c", fg=WHITE,
                 font=("Segoe UI", 27, "bold")).pack(anchor="w")
        tk.Label(hero, text="Dwanaście gier. Jeden portfel. Twój wieczór przy stole zaczyna się tutaj.",
                 bg="#080f1c", fg="#9babc0", font=("Segoe UI", 10)).pack(anchor="w", pady=(4, 0))

        card_specs = [
            ("♠", "BLACKJACK", "STÓŁ KLASYCZNY", "Pięć pól zakładu i własne decyzje dla każdej ręki.", "OTWÓRZ STÓŁ", self.open_blackjack, "#e4bd70"),
            ("♦", "DOUBLE EXPOSURE", "BLACKJACK  ·  ODKRYTY KRUPIER", "Obie karty krupiera odkryte, BJ 1:1, remis dla krupiera i H17.", "OTWÓRZ STÓŁ", self.open_double_exposure, "#63d2d6"),
            ("♛", "BACCARAT", "PUNTO BANCO  ·  8 TALII", "Gracz, Bankier, Remis i zakłady na pary z mapą wyników.", "OTWÓRZ STÓŁ", self.open_baccarat, "#f07b8a"),
            ("◉", "RULETKA", "KOŁO EUROPEJSKIE", "Liczby, splity, corner i pełny układ zakładów.", "ZAKRĘĆ KOŁEM", self.open_roulette, "#e47a83"),
            ("⚄", "CRAPS", "KOŚCI  ·  VEGAS RULES", "Animowane rzuty kośćmi: Pass, Odds, Place, Field i Hardways.", "RZUĆ KOŚĆMI", self.open_craps, "#ef747f"),
            ("♠", "SILESIAN POKER", "TEXAS HOLD’EM", "Stół multiplayer dla 2–8 graczy.", "OTWÓRZ POKERA", self.open_poker, "#7ec6a4"),
            ("✦", "ASTRAL VAULT", "SLOT  ·  FREE SPINS", "Kosmiczne bębny, scatter i bonusowe spiny.", "OTWÓRZ SLOT", self.open_slot, "#a99bff"),
            ("⚒", "THE GOLDEN SEAM", "SLOT  ·  CASCADE", "Górnicza wyprawa z runami i mnożnikiem bonusu.", "ZEJDŹ DO KOPALNI", self.open_golden_seam, "#efc776"),
            ("♞", "WYŚCIGI KONNE", "PADOK  ·  KURSY", "Obstaw konie i oglądaj animowany wyścig.", "WEJDŹ NA TOR", self.open_horse_racing, "#e1bd69"),
            ("✥", "MINY", "KRYPTY  ·  CASH OUT", "Odkrywaj kryształy i wypłać przed trafieniem miny.", "WEJDŹ NA POLE", self.open_mines, "#72dff0"),
            ("↗", "CRASH", "WYKRES  ·  CASH OUT", "Wypłać rosnący mnożnik, zanim runda pęknie.", "URUCHOM CRASH", self.open_crash, "#56e6d3"),
            ("◉", "PLINKO", "PIRAMIDA  ·  250 KULEK", "Dobierz rzędy i ryzyko, puszczaj kulki seriami.", "ZRZUĆ KULKĘ", self.open_plinko, "#70dce3"),
        ]

        grid_wrap = tk.Frame(page, bg="#080f1c")
        grid_wrap.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        grid_canvas = tk.Canvas(grid_wrap, bg="#080f1c", highlightthickness=0)
        scrollbar = tk.Scrollbar(grid_wrap, orient="vertical", command=grid_canvas.yview,
                                 relief="flat", bd=0, bg="#111c2c", troughcolor="#080f1c",
                                 activebackground="#30415a")
        grid_canvas.configure(yscrollcommand=scrollbar.set)
        grid_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        grid = tk.Frame(grid_canvas, bg="#080f1c")
        grid_id = grid_canvas.create_window((0, 0), window=grid, anchor="nw")
        grid.bind("<Configure>", lambda _event: grid_canvas.configure(scrollregion=grid_canvas.bbox("all")))
        grid_canvas.bind("<Configure>", lambda event: grid_canvas.itemconfigure(grid_id, width=event.width))

        cards_per_row = 3
        subcolumns = cards_per_row * 2
        for subcolumn in range(subcolumns):
            grid.grid_columnconfigure(subcolumn, weight=1, uniform="casino-cards")
        total_cards = len(card_specs)
        for index, spec in enumerate(card_specs):
            row, pos = divmod(index, cards_per_row)
            row_start = row * cards_per_row
            row_count = min(cards_per_row, total_cards - row_start)
            offset = cards_per_row - row_count
            grid.grid_rowconfigure(row, minsize=172, weight=1, uniform="casino-rows")
            self.game_card(grid, *spec, row=row, column=offset + pos * 2, columnspan=2)

        def bind_scroll(widget):
            widget.bind("<MouseWheel>", lambda event: (
                grid_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units"), "break")[1])
            for child in widget.winfo_children():
                bind_scroll(child)

        bind_scroll(grid)

        footer = tk.Frame(page, bg="#0c1523", highlightbackground="#1c2a3d", highlightthickness=1)
        footer.pack(fill="x", padx=20, pady=(0, 12))
        tk.Label(footer, text="SALDO ZAPISUJE SIĘ AUTOMATYCZNIE  ·  GRY LOKALNE 4FUN",
                 bg="#0c1523", fg="#72849c", font=("Segoe UI", 8, "bold")).pack(side="left", padx=14, pady=10)
        tk.Button(footer, text="RESET SALDA DO 5000 ZŁ", command=self.reset_bankroll,
                  bg="#182337", fg="#ed9b91", activebackground="#382633",
                  activeforeground="#ffc5b9", relief="flat", font=("Segoe UI", 8, "bold"),
                  padx=12, pady=7, cursor="hand2").pack(side="right", padx=8, pady=6)
        self.refresh_wallet()
        self.lobby_splash = show_loading_screen(self.root, "lobby", duration_ms=850)

    def reset_bankroll(self):
        confirmed = messagebox.askyesno(
            "Reset salda",
            "Czy na pewno chcesz zresetować wspólne saldo kasyna do 5000 zł?",
            parent=self.root,
        )
        if confirmed:
            self.bankroll = self.initial_bankroll
            self.save_bankroll()
            self.refresh_wallet()

    def game_card(self, parent, icon, title, category, description, button_text, command,
                  accent, *, row, column, columnspan=1):
        card = tk.Frame(parent, bg="#101a2b", highlightbackground="#25344a", highlightthickness=1,
                        height=166, bd=0)
        card.grid(row=row, column=column, columnspan=columnspan, sticky="nsew", padx=7, pady=6)
        card.grid_propagate(False)
        inner = tk.Frame(card, bg="#101a2b")
        inner.pack(fill="both", expand=True, padx=14, pady=11)

        top = tk.Frame(inner, bg="#101a2b")
        top.pack(fill="x")
        icon_tile = tk.Label(top, text=icon, bg="#1a2a3d", fg=accent,
                             font=("Segoe UI Symbol", 19, "bold"), width=2, height=1)
        icon_tile.pack(side="left")
        tk.Label(top, text=category, bg="#101a2b", fg=accent,
                 font=("Segoe UI", 7, "bold")).pack(side="right", padx=(5, 0))

        tk.Label(inner, text=title, bg="#101a2b", fg=WHITE,
                 font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x", pady=(8, 2))
        desc_label = tk.Label(inner, text=description, bg="#101a2b", fg="#9aaac0",
                              font=("Segoe UI", 9), wraplength=340, justify="left", anchor="nw")
        desc_label.pack(fill="both", expand=True)
        inner.bind("<Configure>", lambda event, lbl=desc_label: lbl.configure(wraplength=max(180, event.width - 8)))
        tk.Button(inner, text=f"{button_text}   ›", command=command,
                  bg="#d8b66d", fg="#10202a", activebackground="#f0d48b",
                  activeforeground="#10202a", relief="flat", font=("Segoe UI", 8, "bold"),
                  padx=10, pady=7, cursor="hand2", anchor="w").pack(fill="x", pady=(6, 0))

    def refresh_wallet(self):
        if hasattr(self, "wallet_label") and self.wallet_label.winfo_exists():
            self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")

    def open_blackjack(self):
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        BlackjackApp(self.game_window, casino=self)

    def open_double_exposure(self):
        from double_exposure import DoubleExposureApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        DoubleExposureApp(self.game_window, casino=self)

    def open_baccarat(self):
        from baccarat import BaccaratApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        BaccaratApp(self.game_window, casino=self)

    def open_craps(self):
        from craps import CrapsApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        CrapsApp(self.game_window, casino=self)

    def open_roulette(self):
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        RouletteApp(self.game_window, self)

    def open_slot(self):
        from slots import SlotApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        SlotApp(self.game_window, self)

    def open_golden_seam(self):
        from golden_seam.ui import GoldenSeamApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        GoldenSeamApp(self.game_window, self)

    def open_poker(self):
        from poker.ui import PokerApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        PokerApp(self.game_window, self)

    def open_mines(self):
        from mines import MinesApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        MinesApp(self.game_window, self)

    def open_crash(self):
        from crash import CrashApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        CrashApp(self.game_window, self)

    def open_horse_racing(self):
        from horse_racing import HorseRacingApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        HorseRacingApp(self.game_window, self)

    def open_plinko(self):
        from plinko import PlinkoApp
        self.root.withdraw()
        self.game_window = tk.Toplevel(self.root)
        PlinkoApp(self.game_window, self)

    def return_to_lobby(self):
        self.save_bankroll()
        self.game_window = None
        self.show_lobby()

    def close_app(self):
        self.save_bankroll()
        self.root.destroy()


class RouletteApp:
    def __init__(self, root, casino):
        self.root = root
        self.casino = casino
        self.selected_chip = 25
        self.bets = {}
        self.last_bets = {}
        self.last_resolved_bets = {}
        self.winning_payouts = {}
        self.spinning = False
        saved = casino.load_game_state("roulette", {}) or {}
        saved_history = saved.get("spin_history", [])
        if not isinstance(saved_history, list):
            saved_history = []
        self.spin_history = [int(number) for number in saved_history
                             if str(number).lstrip("-").isdigit() and 0 <= int(number) <= 36][:18]
        self.last_number = self.spin_history[0] if self.spin_history else None
        self.root.title("Ruletka Europejska · Stół 21")
        self.root.geometry("1180x820")
        self.root.minsize(980, 720)
        self.root.configure(bg=BG)
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)
        self.fullscreen = False
        self.root.protocol("WM_DELETE_WINDOW", self.close_app)
        self.build_ui()
        self.draw_wheel(self.last_number)
        self.loading_splash = show_loading_screen(self.root, "roulette")

    @property
    def bankroll(self):
        return self.casino.bankroll

    @bankroll.setter
    def bankroll(self, value):
        self.casino.bankroll = max(0, round(float(value), 2))

    @property
    def total_bet(self):
        return sum(sum(stack) for stack in self.bets.values())

    def build_ui(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=22, pady=(15, 10))
        tk.Label(top, text="◉  RULETKA EUROPEJSKA", bg=BG, fg=WHITE,
                 font=("Segoe UI", 20, "bold")).pack(side="left")
        self.wallet_label = tk.Label(top, text="", bg=BG, fg=GOLD,
                                     font=("Segoe UI", 14, "bold"))
        self.wallet_label.pack(side="right", padx=(12, 0))
        self.fullscreen_button = tk.Button(top, text="⛶ PEŁNY EKRAN", command=self.toggle_fullscreen,
                                           bg="#173a30", fg=WHITE, activebackground=GOLD,
                                           activeforeground=BG, relief="flat", font=("Segoe UI", 9, "bold"),
                                           padx=10, pady=7, cursor="hand2")
        self.fullscreen_button.pack(side="right", padx=8)
        tk.Button(top, text="‹ LOBBY", command=self.close_app, bg="#173a30", fg=WHITE,
                  activebackground=GOLD, activeforeground=BG, relief="flat",
                  font=("Segoe UI", 9, "bold"), padx=10, pady=7, cursor="hand2").pack(side="right")
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=20)
        wheel_column = tk.Frame(body, bg=BG)
        wheel_column.pack(side="left", fill="y", padx=(0, 16))
        self.wheel = tk.Canvas(wheel_column, width=350, height=380, bg=BG, highlightthickness=0)
        self.wheel.pack(side="top", fill="x")
        history_panel = tk.Frame(wheel_column, bg="#0d2b24", highlightbackground="#315346",
                                 highlightthickness=1)
        history_panel.pack(side="top", fill="x", pady=(2, 0))
        history_header = tk.Frame(history_panel, bg="#0d2b24")
        history_header.pack(fill="x", padx=10, pady=(7, 1))
        tk.Label(history_header, text="HISTORIA SPINÓW", bg="#0d2b24", fg=GOLD,
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Label(history_header, text="OSTATNIE 18", bg="#0d2b24", fg=MUTED,
                 font=("Segoe UI", 7, "bold")).pack(side="right")
        self.history_canvas = tk.Canvas(history_panel, width=350, height=124,
                                        bg="#0d2b24", highlightthickness=0)
        self.history_canvas.pack(fill="x", padx=3, pady=(1, 5))
        board_area = tk.Frame(body, bg=BG)
        board_area.pack(side="left", fill="both", expand=True)
        self.board = tk.Canvas(board_area, bg=FELT, highlightthickness=1,
                               highlightbackground="#356b55", height=390)
        self.board.pack(fill="both", expand=True)
        self.board.bind("<Configure>", lambda _e: self.draw_board())
        self.board.bind("<Button-3>", self.undo_bet_at)
        self.root.bind_all("<B1-Motion>", self.move_bet_drag)
        self.root.bind_all("<ButtonRelease-1>", self.end_bet_drag)
        self.drag_amount = None
        self.target_anchors = {}
        self.status = tk.Label(board_area, text="Wybierz żeton, potem kliknij pole zakładu.",
                               bg=BG, fg=MUTED, font=("Segoe UI", 10))
        self.status.pack(anchor="w", pady=(9, 2))
        tk.Label(board_area, text="WYPŁATY: LICZBA 35:1  ·  SPLIT 17:1  ·  STREET 11:1  ·  CORNER 8:1  ·  TUZIN/KOLUMNA 2:1",
                 bg=BG, fg="#789387", font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 3))

        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=22, pady=(8, 15))
        self.repeat_frame = tk.Frame(bottom, bg=BG)
        self.repeat_frame.pack(fill="x", pady=(0, 7))
        self.repeat_buttons = []
        for label, repeat in [("POSTAW PONOWNIE I GRAJ", True), ("POSTAW PONOWNIE", False)]:
            button = tk.Button(self.repeat_frame, text=label,
                               command=lambda run=repeat: self.repeat_last_bets(run),
                               bg="#d8b66d" if repeat else "#173a30",
                               fg="#10251e" if repeat else WHITE, activebackground=GOLD,
                               activeforeground=BG, relief="flat", font=("Segoe UI", 9, "bold"),
                               padx=13, pady=9, cursor="hand2")
            button.pack(side="right", padx=(7, 0))
            self.repeat_buttons.append(button)
        self.repeat_frame.pack_forget()
        self.chip_frame = tk.Frame(bottom, bg=BG)
        self.chip_frame.pack(side="left")
        tk.Label(self.chip_frame, text="PRZECIĄGNIJ ŻETON NA PLANSZĘ · PRAWY KLIK COFA", bg=BG, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 3))
        self.chip_canvas = tk.Canvas(self.chip_frame, width=410, height=52, bg=BG, highlightthickness=0)
        self.chip_canvas.pack(anchor="w")
        self.chip_canvas.bind("<ButtonPress-1>", self.begin_bet_drag)
        self.chip_canvas.bind("<ButtonRelease-1>", self.end_bet_drag)
        self.clear_button = tk.Button(bottom, text="WYCZYŚĆ ZAKŁADY", command=self.clear_bets,
                                      bg="#173a30", fg=WHITE, activebackground=GOLD,
                                      relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=10)
        self.clear_button.pack(side="right", padx=(7, 0))
        self.spin_button = tk.Button(bottom, text="ZAKRĘĆ KOŁEM", command=self.spin,
                                     bg="#d8b66d", fg="#10251e", activebackground="#f0d48b",
                                     relief="flat", font=("Segoe UI", 10, "bold"), padx=18, pady=10)
        self.spin_button.pack(side="right", padx=(7, 0))
        self.update_ui()
        self.draw_board()

    @staticmethod
    def number_at(row, column):
        return (column-1)*3 + (3-row)

    @staticmethod
    def bet_key(kind, *numbers):
        return (kind, *sorted(numbers))

    def draw_board(self):
        if not hasattr(self, "board") or not self.board.winfo_exists(): return
        c = self.board
        c.delete("all")
        self.hit_targets = []
        self.target_anchors = {}
        self.number_cells = []
        width, height = c.winfo_width(), c.winfo_height()
        if width < 100: return
        grid_width = min(720, width-34)
        cell_width = grid_width/13
        cell_height = min(54, max(42, (height-190)/3))
        x0 = (width-grid_width)/2
        y0 = 18
        grid_bottom = y0+3*cell_height

        c.create_rectangle(x0, y0, x0+cell_width, grid_bottom,
                           fill=ROULETTE_GREEN, outline=WHITE, width=2)
        c.create_text(x0+cell_width/2, y0+1.5*cell_height, text="0", fill=WHITE,
                      font=("Segoe UI", 18, "bold"))
        self.target_anchors[("number", 0)] = (x0+cell_width/2, y0+1.5*cell_height)
        self.number_cells.append((("number", 0), x0, y0, x0+cell_width, y0+3*cell_height))

        grid = {}
        centers = {}
        for column in range(1, 13):
            for row in range(3):
                number = self.number_at(row, column)
                x1, x2 = x0+column*cell_width, x0+(column+1)*cell_width
                y1, y2 = y0+row*cell_height, y0+(row+1)*cell_height
                color = ROULETTE_RED if number in RED_NUMBERS else BLACK
                c.create_rectangle(x1, y1, x2, y2, fill=color, outline="#d9d4c7", width=1)
                cx, cy = (x1+x2)/2, (y1+y2)/2
                c.create_text(cx, cy, text=str(number), fill=WHITE,
                              font=("Segoe UI", 14, "bold"))
                grid[(row, column)] = number
                centers[number] = (cx, cy)
                key = ("number", number)
                self.target_anchors[key] = (cx, cy)
                self.number_cells.append((key, x1, y1, x2, y2))

        # Split bets along a shared border between two numbered cells.
        for row in range(3):
            for column in range(1, 12):
                key = self.bet_key("split", grid[(row, column)], grid[(row, column+1)])
                x, y = x0+(column+1)*cell_width, y0+(row+.5)*cell_height
                self.target_anchors[key] = (x, y)
                self.hit_targets.append((key, x, y, 9))
                c.create_oval(x-4, y-4, x+4, y+4, fill=GOLD, outline=WHITE)
        for row in range(2):
            for column in range(1, 13):
                key = self.bet_key("split", grid[(row, column)], grid[(row+1, column)])
                x, y = x0+(column+.5)*cell_width, y0+(row+1)*cell_height
                self.target_anchors[key] = (x, y)
                self.hit_targets.append((key, x, y, 9))
                c.create_oval(x-4, y-4, x+4, y+4, fill=GOLD, outline=WHITE)
        # Zero can split with the three numbers printed next to it.
        for row in range(3):
            number = grid[(row, 1)]
            key = self.bet_key("split", 0, number)
            x, y = x0+cell_width, y0+(row+.5)*cell_height
            self.target_anchors[key] = (x, y)
            self.hit_targets.append((key, x, y, 10))
        key = self.bet_key("corner", 0, 1, 2, 3)
        x, y = x0+cell_width, y0+cell_height
        self.target_anchors[key] = (x, y)
        self.hit_targets.append((key, x, y, 10))

        # A street marker sits at the left edge of each vertical three-number row.
        for column in range(1, 13):
            numbers = tuple(sorted(grid[(row, column)] for row in range(3)))
            key = self.bet_key("street", *numbers)
            x, y = x0+column*cell_width-11, y0+1.5*cell_height
            self.target_anchors[key] = (x, y)
            self.hit_targets.append((key, x, y, 9))
            c.create_oval(x-6, y-6, x+6, y+6, fill=GOLD, outline=WHITE, width=1)

        # Four-number corner bets at every intersection inside the number grid.
        for row in range(2):
            for column in range(1, 12):
                numbers = (grid[(row, column)], grid[(row, column+1)],
                           grid[(row+1, column)], grid[(row+1, column+1)])
                key = self.bet_key("corner", *numbers)
                x, y = x0+(column+1)*cell_width, y0+(row+1)*cell_height
                self.target_anchors[key] = (x, y)
                self.hit_targets.append((key, x, y, 9))
                c.create_oval(x-5, y-5, x+5, y+5, fill="#f8e6ae", outline=WHITE)

        outside = [
            ("low", "1–18"), ("even", "PARZYSTE"), ("red", "CZERWONE"),
            ("black", "CZARNE"), ("odd", "NIEPARZYSTE"), ("high", "19–36"),
            ("dozen1", "1. TUZIN"), ("dozen2", "2. TUZIN"), ("dozen3", "3. TUZIN"),
            ("column1", "KOLUMNA 1"), ("column2", "KOLUMNA 2"), ("column3", "KOLUMNA 3"),
        ]
        outside_width = grid_width/6
        outside_height = 42
        outside_y = grid_bottom+12
        for i, (key, label) in enumerate(outside):
            row, col = divmod(i, 6)
            x1, y1 = x0+col*outside_width, outside_y+row*(outside_height+7)
            x2, y2 = x1+outside_width-3, y1+outside_height
            fill = ROULETTE_RED if key == "red" else BLACK if key == "black" else "#174b3a"
            c.create_rectangle(x1, y1, x2, y2, fill=fill, outline="#c9b986", width=1)
            c.create_text((x1+x2)/2, (y1+y2)/2, text=label, fill=WHITE,
                          font=("Segoe UI", 8, "bold"))
            self.target_anchors[key] = ((x1+x2)/2, (y1+y2)/2)
            self.hit_targets.append((key, x1, y1, x2, y2))
        self.draw_bet_markers()

    def draw_bet_markers(self):
        c = self.board
        visible_bets = self.bets if self.bets else self.last_resolved_bets
        for key, chips in visible_bets.items():
            if key not in self.target_anchors: continue
            x, y = self.target_anchors[key]
            won = key in self.winning_payouts and not self.bets
            color = dict(CHIPS).get(chips[-1], GOLD) if self.bets else "#68776f"
            if won:
                c.create_oval(x-17, y-17, x+17, y+17, outline="#a6f2bc", width=3)
            c.create_oval(x-12, y-12, x+12, y+12, fill=color,
                          outline="#a6f2bc" if won else WHITE, width=2 if won else 1)
            label = f"+{self.winning_payouts[key]}" if won else str(sum(chips))
            c.create_text(x, y, text=label, fill=WHITE if won else "#12211a",
                          font=("Segoe UI", 7, "bold"))

    def target_at(self, x, y):
        if not hasattr(self, "hit_targets"): return None
        outside = [t for t in self.hit_targets if len(t) == 5]
        for key, x1, y1, x2, y2 in outside:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return key
        markers = sorted((t for t in self.hit_targets if len(t) == 4),
                         key=lambda item: 0 if item[0][0] == "corner" else 1)
        nearest = None
        distance = float("inf")
        for key, cx, cy, radius in markers:
            current = (x-cx)**2+(y-cy)**2
            if current <= radius**2 and current < distance:
                nearest, distance = key, current
        if nearest is not None:
            return nearest
        for key, x1, y1, x2, y2 in self.number_cells:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return key
        return None

    def begin_bet_drag(self, event):
        if self.spinning: return
        self.drag_amount = CHIPS[max(0, min(len(CHIPS)-1, int(event.x//80)))][0]
        self.selected_chip = self.drag_amount
        self.update_ui()
        self.move_bet_drag(event)

    def move_bet_drag(self, event):
        if self.drag_amount is None: return
        self.board.delete("drag-ghost")
        x, y = event.x_root-self.board.winfo_rootx(), event.y_root-self.board.winfo_rooty()
        if 0 <= x <= self.board.winfo_width() and 0 <= y <= self.board.winfo_height():
            color = dict(CHIPS).get(self.drag_amount, GOLD)
            self.board.create_oval(x-15, y-15, x+15, y+15, fill=color,
                                   outline=WHITE, width=2, tags="drag-ghost")
            self.board.create_text(x, y, text=str(self.drag_amount), fill="#17231f",
                                   font=("Segoe UI", 7, "bold"), tags="drag-ghost")

    def end_bet_drag(self, event):
        if self.drag_amount is None: return
        amount = self.drag_amount
        x, y = event.x_root-self.board.winfo_rootx(), event.y_root-self.board.winfo_rooty()
        key = self.target_at(x, y)
        self.drag_amount = None
        self.board.delete("drag-ghost")
        if key is not None:
            if self.bankroll >= amount and not self.spinning:
                self.bankroll -= amount
                self.bets.setdefault(key, []).append(amount)
                self.last_resolved_bets = {}
                self.winning_payouts = {}
                play_effect("chip")
                self.casino.save_bankroll()
                self.status.config(text=f"Żeton {amount} zł · stawka łącznie {self.total_bet} zł")
            else:
                self.status.config(text="Za mało środków na ten żeton.")
            self.update_ui()

    def undo_bet_at(self, event):
        key = self.target_at(event.x, event.y)
        if self.spinning or key is None: return "break"
        stack = self.bets.get(key, [])
        if stack:
            amount = stack.pop()
            self.bankroll += amount
            play_effect("chip")
            if not stack: self.bets.pop(key, None)
            self.casino.save_bankroll()
            self.status.config(text=f"Cofnięto żeton {amount} zł.")
            self.update_ui()
        return "break"

    def clear_bets(self):
        if self.spinning: return
        self.bankroll += self.total_bet
        self.bets.clear()
        self.last_resolved_bets = {}
        self.winning_payouts = {}
        self.casino.save_bankroll()
        self.status.config(text="Zakłady zwrócone do salda.")
        self.update_ui()

    def repeat_last_bets(self, spin_after):
        if self.spinning or not self.last_bets: return
        total = sum(sum(stack) for stack in self.last_bets.values())
        if total > self.bankroll:
            self.status.config(text=f"Poprzednie zakłady: {total} zł · dostępne saldo: {self.bankroll} zł.")
            return
        self.bankroll -= total
        self.bets = {key: list(stack) for key, stack in self.last_bets.items()}
        play_effect("chip")
        self.last_resolved_bets = {}
        self.winning_payouts = {}
        self.casino.save_bankroll()
        self.status.config(text=f"Poprzedni układ ustawiony · {total} zł.")
        self.update_ui()
        if spin_after:
            self.spin()

    def spin(self):
        if self.spinning or not self.bets: return
        self.last_bets = {key: list(stack) for key, stack in self.bets.items()}
        self.repeat_frame.pack_forget()
        self.spinning = True
        self.spin_button.config(state="disabled", text="KOŁO SIĘ KRĘCI…")
        self.status.config(text="Powodzenia przy stole…")
        play_effect("wheel")
        self.root.after(1900, lambda: play_effect("ball") if self.spinning else None)
        result = random.SystemRandom().randrange(37)
        frames = 32

        def animate(frame=0):
            if frame < frames:
                self.draw_wheel(random.randrange(37), frame*17)
                self.root.after(55 + frame*3, lambda: animate(frame+1))
            else:
                self.last_number = result
                self.draw_wheel(result)
                self.resolve(result)
        animate()

    def resolve(self, number):
        winning_color = "green" if number == 0 else "red" if number in RED_NUMBERS else "black"
        gross = 0
        total_staked = self.total_bet
        self.winning_payouts = {}
        for key, chips in self.bets.items():
            if isinstance(key, tuple):
                kind = key[0]
                multiplier = {"number": 36, "split": 18, "street": 12, "corner": 9}[kind]
                wins = number in key[1:]
            elif key == "red": wins, multiplier = winning_color == "red", 2
            elif key == "black": wins, multiplier = winning_color == "black", 2
            elif key == "even": wins, multiplier = number != 0 and number % 2 == 0, 2
            elif key == "odd": wins, multiplier = number % 2 == 1, 2
            elif key == "low": wins, multiplier = 1 <= number <= 18, 2
            elif key == "high": wins, multiplier = 19 <= number <= 36, 2
            elif key.startswith("dozen"):
                dozen = int(key[-1])
                wins, multiplier = (dozen-1)*12 < number <= dozen*12, 3
            else:
                column = int(key[-1])
                wins, multiplier = number != 0 and (number-1) % 3 + 1 == column, 3
            if wins:
                payout = sum(chips) * multiplier
                gross += payout
                self.winning_payouts[key] = payout
        self.last_resolved_bets = {key: list(stack) for key, stack in self.bets.items()}
        self.bets.clear()
        self.bankroll += gross
        self.spin_history.insert(0, int(number))
        self.spin_history = self.spin_history[:18]
        self.casino.save_game_state("roulette", {"spin_history": self.spin_history})
        color_text = "zielone" if number == 0 else "czerwone" if winning_color == "red" else "czarne"
        self.status.config(text=f"Wypadło {number} · {color_text}. Zwrot wygranych zakładów: {gross} zł.")
        if gross:
            play_effect("win")
        self.spinning = False
        self.spin_button.config(state="normal", text="ZAKRĘĆ KOŁEM")
        self.update_ui()
        net_win = gross-total_staked
        if net_win > 0:
            self.show_win_banner(net_win)

    def draw_wheel(self, result=None, rotation=0):
        c = self.wheel
        c.delete("all")
        cx, cy = 175, 175
        c.create_oval(17, 17, 333, 333, fill="#472b19", outline=GOLD, width=3)
        c.create_oval(32, 32, 318, 318, fill="#0a211b", outline="#9e7940", width=2)
        for index, n in enumerate(EUROPEAN_WHEEL):
            angle = math.radians(index*360/37 + rotation - 90)
            x, y = cx + math.cos(angle)*123, cy + math.sin(angle)*123
            color = ROULETTE_GREEN if n == 0 else ROULETTE_RED if n in RED_NUMBERS else BLACK
            c.create_oval(x-15, y-15, x+15, y+15, fill=color, outline=GOLD if n == result else "#b9975b" if n == 0 else FELT,
                          width=2 if n == result else 1)
            c.create_text(x, y, text=str(n), fill=WHITE, font=("Segoe UI", 7, "bold"))
        c.create_oval(cx-68, cy-68, cx+68, cy+68, fill="#0d2b24", outline=GOLD, width=2)
        display = "·" if result is None else str(result)
        color = WHITE if result is None or result == 0 else "#f06a70" if result in RED_NUMBERS else WHITE
        c.create_text(cx, cy-5, text=display, fill=color, font=("Segoe UI", 28, "bold"))
        c.create_text(cx, 354, text="RULETKA EUROPEJSKA · JEDNO ZERO", fill=MUTED,
                      font=("Segoe UI", 8, "bold"))

    def update_ui(self):
        self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")
        self.chip_canvas.delete("all")
        for i, (amount, color) in enumerate(CHIPS):
            x = 40+i*80
            disabled = self.spinning or self.bankroll < amount
            self.chip_canvas.create_oval(x-21, 4, x+21, 46,
                                         fill="#53645d" if disabled else color,
                                         outline=GOLD if amount == self.selected_chip else WHITE,
                                         width=3 if amount == self.selected_chip else 1)
            self.chip_canvas.create_text(x, 25, text=str(amount), fill="#17231f",
                                         font=("Segoe UI", 8, "bold"))
        self.draw_board()
        self.draw_history()
        self.spin_button.config(state="normal" if self.bets and not self.spinning else "disabled")
        self.clear_button.config(state="normal" if self.bets and not self.spinning else "disabled")
        if self.last_bets and self.last_resolved_bets and not self.bets and not self.spinning:
            self.repeat_frame.pack(fill="x", pady=(0, 7), before=self.chip_frame)
            total = sum(sum(stack) for stack in self.last_bets.values())
            for button in self.repeat_buttons:
                button.config(state="normal" if total <= self.bankroll else "disabled")
        else:
            self.repeat_frame.pack_forget()

    def draw_history(self):
        if not hasattr(self, "history_canvas") or not self.history_canvas.winfo_exists():
            return
        canvas = self.history_canvas
        canvas.delete("all")
        if not self.spin_history:
            canvas.create_text(157, 60, text="Wyniki pojawią się po pierwszym spinie",
                               fill="#88a093", font=("Segoe UI", 8))
            return
        diameter = 34
        for index, number in enumerate(self.spin_history):
            column, row = index % 6, index // 6
            cx, cy = 27 + column*51, 22 + row*39
            color = ROULETTE_GREEN if number == 0 else ROULETTE_RED if number in RED_NUMBERS else BLACK
            canvas.create_oval(cx-diameter/2-2, cy-diameter/2-2,
                               cx+diameter/2+2, cy+diameter/2+2,
                               fill="#d5b35e" if index == 0 else "#446253",
                               outline="", width=0)
            canvas.create_oval(cx-diameter/2, cy-diameter/2,
                               cx+diameter/2, cy+diameter/2,
                               fill=color, outline=WHITE if index == 0 else "#a9b5aa",
                               width=2 if index == 0 else 1)
            canvas.create_text(cx, cy, text=str(number), fill=WHITE,
                               font=("Segoe UI", 9, "bold"))
        canvas.create_text(340, 118, text="NAJNOWSZY", anchor="e", fill=GOLD,
                           font=("Segoe UI", 6, "bold"))

    def show_win_banner(self, amount):
        c = self.board
        c.delete("roulette-win")
        width, height = c.winfo_width(), c.winfo_height()
        x, y = width/2, height*.43
        label = f"WYGRANA  +{amount} zł"
        c.create_rectangle(x-165, y-27, x+165, y+27, fill="#09271f", outline=GOLD,
                           width=2, tags="roulette-win")
        title = c.create_text(x, y, text=label, fill="#f3d783",
                              font=("Segoe UI", 18, "bold"), tags="roulette-win")

        def animate(frame=0):
            if frame >= 22 or not c.winfo_exists():
                c.delete("roulette-win")
                return
            if frame < 7:
                c.itemconfigure(title, font=("Segoe UI", 18+frame, "bold"))
                c.move("roulette-win", 0, -1.5)
            elif frame > 14:
                colors = ["#e6d17e", "#b3b070", "#7d956d", "#4e705d", "#09271f", "#09271f", "#09271f"]
                c.itemconfigure(title, fill=colors[min(frame-15, len(colors)-1)])
            self.root.after(85, lambda: animate(frame+1))
        animate()

    def toggle_fullscreen(self, _event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)
        self.fullscreen_button.config(text="⛶ WYJDŹ Z PEŁNEGO EKRANU" if self.fullscreen else "⛶ PEŁNY EKRAN")
        return "break"

    def exit_fullscreen(self, _event=None):
        if self.fullscreen:
            self.fullscreen = False
            self.root.attributes("-fullscreen", False)
            self.fullscreen_button.config(text="⛶ PEŁNY EKRAN")
            return "break"

    def close_app(self):
        if self.bets:
            self.bankroll += self.total_bet
            self.bets.clear()
        self.casino.save_bankroll()
        self.root.destroy()
        self.casino.return_to_lobby()


if __name__ == "__main__":
    root = tk.Tk()
    CasinoApp(root)
    root.mainloop()
