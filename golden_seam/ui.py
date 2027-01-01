"""Tkinter presentation for The Golden Seam. All results come from GameEngine."""

from __future__ import annotations

import json
import math
import random
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from . import config
from .audio import AudioController
from .engine import GameEngine, SpinOutcome, WayWin
from loading_screen import show_loading_screen


BG = "#101216"
PANEL = "#191a1d"
GOLD = "#d4a64c"
LIGHT_GOLD = "#f6d68b"
DARK_GOLD = "#76501d"
BURGUNDY = "#651f29"
GREEN = "#17664e"
TEXT = "#f2eee5"
MUTED = "#9a968d"


def money(cents: int) -> str:
    value = max(0, int(cents))
    whole, remainder = divmod(value, 100)
    return f"{whole:,}".replace(",", " ") + f",{remainder:02d} zł"


def multiplier_text(value) -> str:
    return format(value.normalize(), "f").replace(".", ",")


def cents_from_wallet(wallet: float) -> int:
    return max(0, int(round(float(wallet)*100)))


class GoldenSeamApp:
    def __init__(self, root: tk.Toplevel, casino):
        self.root = root
        self.casino = casino
        saved = casino.load_game_state("golden_seam", {}) or {}
        self.engine = GameEngine(state=saved.get("engine", {}))
        self.display_multiplier = self.engine.bonus_multiplier
        self.display_bonus_pool_cents = self.engine.bonus_pool_cents
        self.bet_cents = int(saved.get("bet_cents", 100))
        if self.bet_cents not in config.BET_STEPS_CENTS:
            self.bet_cents = 100
        self.settings = dict(config.SETTINGS_DEFAULTS)
        self.settings.update(saved.get("settings", {}))
        self.pending_event = (SpinOutcome.from_dict(saved["pending_event"])
                              if saved.get("pending_event") else None)
        self.last_win_cents = int(saved.get("last_win_cents", 0))
        self.phase = "IDLE"
        self.auto_remaining = 0
        self.auto_free_running = False
        self.free_auto_paused = bool(saved.get("free_auto_paused", False))
        self.stop_requested = False
        self.visual_rng = random.Random()
        self.rune_display: dict[tuple[int, int], int] = {}
        self.toast_text = "THE VEIN IS QUIET · PLACE YOUR STAKE"
        self.toast_color = MUTED
        self.audio = AudioController(
            effects_volume=self.settings["effects_volume"],
            music_volume=self.settings["music_volume"], muted=self.settings["muted"],
        )

        root.title("THE GOLDEN SEAM · Silesian Casino")
        root.geometry("1440x850")
        root.minsize(1180, 700)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close_app)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        self.fullscreen = False
        self._build_ui()
        self._render()
        startup_action = None
        if self.pending_event:
            self.phase = "SPINNING"
            startup_action = self._present_pending
        elif self.engine.bonus_active:
            self._set_toast("BONUS WZNOWIONY · PULA ZOSTAŁA ZACHOWANA", LIGHT_GOLD)
            if self.settings["auto_free_spins"] and not self.free_auto_paused:
                self.auto_free_running = True
                startup_action = self._continue_free_automatic
            else:
                self.phase = "FREE_SPIN_READY"
                self._render()
        self.loading_splash = show_loading_screen(self.root, "golden_seam", on_complete=startup_action)
        self._start_music_if_available()

    @property
    def wallet_cents(self) -> int:
        return cents_from_wallet(self.casino.bankroll)

    def animation_delay(self, milliseconds: int) -> int:
        speed = max(50, min(150, int(self.settings.get("animation_speed", 100))))
        return max(1, round(milliseconds * 100 / speed))

    def presentation_pause(self, milliseconds: int) -> int:
        if self.settings["turbo"]:
            return max(120, round(milliseconds*.18))
        if self.settings["reduced_animations"]:
            return max(220, round(milliseconds*.45))
        return self.animation_delay(milliseconds)

    def _set_wallet_cents(self, amount: int) -> None:
        self.casino.bankroll = round(max(0, int(amount))/100, 2)

    def _build_ui(self) -> None:
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        header = tk.Frame(self.root, bg=BG)
        header.grid(row=0, column=0, sticky="ew", padx=22, pady=(12, 6))
        tk.Label(header, text="⚒  THE GOLDEN SEAM", bg=BG, fg=LIGHT_GOLD,
                 font=("Segoe UI", 23, "bold")).pack(side="left")
        tk.Label(header, text="THE TREASURE BENEATH", bg=BG, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(14, 0), pady=(9, 0))
        self.header_buttons = tk.Frame(header, bg=BG)
        self.header_buttons.pack(side="right")
        self._small_button(self.header_buttons, "‹ LOBBY", self.close_app).pack(side="left", padx=4)
        self._small_button(self.header_buttons, "ⓘ INFO", self.show_info).pack(side="left", padx=4)
        self._small_button(self.header_buttons, "STATISTICS", self.show_statistics).pack(side="left", padx=4)
        self._small_button(self.header_buttons, "PAYTABLE", self.show_paytable).pack(side="left", padx=4)
        self._small_button(self.header_buttons, "⚙ SETTINGS", self.show_settings).pack(side="left", padx=4)
        self.mute_button = self._small_button(self.header_buttons, "♪ SOUND", self.toggle_mute)
        self.mute_button.pack(side="left", padx=4)
        self.fullscreen_button = self._small_button(self.header_buttons, "⛶ FULLSCREEN", self.toggle_fullscreen)
        self.fullscreen_button.pack(side="left", padx=4)

        self.stage = tk.Canvas(self.root, bg=BG, highlightthickness=1,
                               highlightbackground="#5b4b2d")
        self.stage.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 8))
        self.stage.bind("<Configure>", lambda _event: self._render())

        footer = tk.Frame(self.root, bg=PANEL, highlightbackground="#3c3528", highlightthickness=1)
        footer.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 14))
        footer.grid_columnconfigure(1, weight=1)
        info = tk.Frame(footer, bg=PANEL)
        info.grid(row=0, column=0, sticky="nsw", padx=14, pady=10)
        self.balance_value = tk.StringVar()
        self.last_win_value = tk.StringVar()
        self.bet_value = tk.StringVar()
        self._metric(info, "SALDO", self.balance_value, 0, GOLD)
        self._metric(info, "OSTATNIA WYGRANA", self.last_win_value, 1, LIGHT_GOLD)
        self._metric(info, "STAWKA", self.bet_value, 2, TEXT)

        controls = tk.Frame(footer, bg=PANEL)
        controls.grid(row=0, column=1, sticky="nsew", padx=8, pady=10)
        stake = tk.Frame(controls, bg=PANEL)
        stake.pack(side="left", padx=(0, 12))
        tk.Label(stake, text="BET", bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack()
        bet_row = tk.Frame(stake, bg=PANEL)
        bet_row.pack(pady=(2, 0))
        self._small_button(bet_row, "‹", lambda: self.step_bet(-1), width=3).pack(side="left", padx=2)
        self.bet_display = tk.Label(bet_row, text="", bg="#25231f", fg=LIGHT_GOLD,
                                    font=("Segoe UI", 12, "bold"), padx=10, pady=5)
        self.bet_display.pack(side="left", padx=2)
        self._small_button(bet_row, "›", lambda: self.step_bet(1), width=3).pack(side="left", padx=2)
        self.bet_combo = ttk.Combobox(stake, state="readonly", width=10,
                                      values=[money(value) for value in config.BET_STEPS_CENTS])
        self.bet_combo.pack(pady=(4, 0))
        self.bet_combo.bind("<<ComboboxSelected>>", self.choose_bet)

        spin_controls = tk.Frame(controls, bg=PANEL)
        spin_controls.pack(side="left", expand=True)
        self.spin_button = tk.Button(spin_controls, text="⛏  SPIN", command=self.spin,
                                     bg="#d4a64c", fg="#17130d", activebackground=LIGHT_GOLD,
                                     relief="flat", font=("Segoe UI", 13, "bold"), padx=24, pady=11,
                                     cursor="hand2")
        self.spin_button.pack(side="left", padx=4)
        self.auto_buttons = []
        for count in (10, 25, 50):
            button = self._small_button(spin_controls, f"AUTO ×{count}", lambda n=count: self.start_auto(n))
            button.pack(side="left", padx=3)
            self.auto_buttons.append(button)
        self.stop_button = self._small_button(spin_controls, "STOP", self.stop_auto)
        self.stop_button.pack(side="left", padx=3)
        self.turbo_var = tk.BooleanVar(value=bool(self.settings["turbo"]))
        tk.Checkbutton(spin_controls, text="TURBO", variable=self.turbo_var,
                       command=self.change_turbo, bg=PANEL, fg=MUTED,
                       selectcolor="#2a241b", activebackground=PANEL,
                       activeforeground=LIGHT_GOLD, font=("Segoe UI", 8, "bold")).pack(side="left", padx=8)

        self.buy_panel = tk.Frame(controls, bg=PANEL)
        self.buy_panel.pack(side="right", padx=(10, 0))
        self.standard_buy = tk.Button(self.buy_panel, text="STANDARD BUY", command=lambda: self.buy_bonus("standard"),
                                      bg="#33291d", fg=LIGHT_GOLD, activebackground=GOLD,
                                      relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=7,
                                      cursor="hand2")
        self.standard_buy.pack(fill="x", pady=2)
        self.super_buy = tk.Button(self.buy_panel, text="SUPER BUY", command=lambda: self.buy_bonus("super"),
                                   bg=BURGUNDY, fg=TEXT, activebackground="#8a3941",
                                   relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=7,
                                   cursor="hand2")
        self.super_buy.pack(fill="x", pady=2)

        status_row = tk.Frame(footer, bg=PANEL)
        status_row.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 8))
        self.status_label = tk.Label(status_row, text="", bg=PANEL, fg=MUTED,
                                     font=("Segoe UI", 9, "bold"), anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.bonus_meter = tk.Label(status_row, text="", bg="#211e19", fg=LIGHT_GOLD,
                                    font=("Segoe UI", 10, "bold"), padx=11, pady=5)
        self.bonus_meter.pack(side="right")

    @staticmethod
    def _small_button(parent, text, command, width=None):
        button = tk.Button(parent, text=text, command=command, bg="#242321", fg=TEXT,
                           activebackground="#54452b", activeforeground=LIGHT_GOLD,
                           relief="flat", font=("Segoe UI", 8, "bold"), padx=9, pady=7,
                           cursor="hand2")
        if width:
            button.config(width=width)
        return button

    @staticmethod
    def _metric(parent, title, variable, column, color):
        panel = tk.Frame(parent, bg=PANEL)
        panel.grid(row=0, column=column, padx=(0, 13), sticky="w")
        tk.Label(panel, text=title, bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 7, "bold")).pack(anchor="w")
        tk.Label(panel, textvariable=variable, bg=PANEL, fg=color,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(2, 0))

    def _render(self) -> None:
        if not hasattr(self, "stage") or not self.stage.winfo_exists():
            return
        self.balance_value.set(money(self.wallet_cents))
        self.last_win_value.set(money(self.last_win_cents))
        self.bet_value.set(money(self.bet_cents))
        self.bet_display.config(text=money(self.bet_cents))
        self.bet_combo.set(money(self.bet_cents))
        active = self.engine.bonus_active
        busy = self.phase not in ("IDLE", "FREE_SPIN_READY", "GAME_OVER")
        self.spin_button.config(
            text="⛏  FREE SPIN" if active else "⛏  SPIN",
            state="disabled" if busy else "normal",
        )
        for button in self.auto_buttons:
            button.config(state="disabled" if busy or active or not self.settings["auto_paid_spins"] else "normal")
        stop_available = bool(self.auto_remaining or self.auto_free_running or
                              (self.pending_event is not None and
                               self.phase in ("SPINNING", "FREE_SPIN_RESOLVING")))
        self.stop_button.config(state="normal" if stop_available else "disabled")
        stake_locked = busy or active
        for child in self.bet_display.master.winfo_children():
            if isinstance(child, tk.Button):
                child.config(state="disabled" if stake_locked else "normal")
        if active or not self.settings["bonus_buy_enabled"]:
            self.buy_panel.pack_forget()
        elif not self.buy_panel.winfo_manager():
            self.buy_panel.pack(side="right", padx=(10, 0))
        self.standard_buy.config(text=f"STANDARD · {money(self.bet_cents*80)}", state="normal" if self.wallet_cents >= self.bet_cents*80 and not busy else "disabled")
        self.super_buy.config(text=f"SUPER · {money(self.bet_cents*180)}", state="normal" if self.wallet_cents >= self.bet_cents*180 and not busy else "disabled")
        self.mute_button.config(text="♪ MUTED" if self.settings["muted"] else "♪ SOUND")
        if active:
            self.bonus_meter.config(text=(f"THE GOLDEN FORGE   ·   MULTIPLIER ×{self.display_multiplier}"
                                          f"   ·   FREE SPINS {self.engine.bonus_spins_remaining}"
                                          f"   ·   BONUS WIN {money(self.display_bonus_pool_cents)}"))
        else:
            self.bonus_meter.config(text="")
        self.status_label.config(text=self.toast_text, fg=self.toast_color)
        self.draw_board()

    def _set_toast(self, text: str, color: str = MUTED) -> None:
        self.toast_text = text
        self.toast_color = color
        if hasattr(self, "status_label") and self.status_label.winfo_exists():
            self.status_label.config(text=text, fg=color)

    def draw_board(self, board: list[list[str]] | None = None, *,
                   highlight: set[tuple[int, int]] | None = None,
                   paths: list[list[tuple[int, int]]] | None = None,
                   line_progress: float = 1.0, rune_values: dict[tuple[int, int], int] | None = None,
                   fall_offset: float = 0, overlay: str | None = None,
                   overlay_color: str = LIGHT_GOLD) -> None:
        c = self.stage
        c.delete("all")
        width, height = c.winfo_width(), c.winfo_height()
        if width < 100 or height < 100:
            return
        for stripe in range(24):
            y = height*stripe/24
            c.create_rectangle(0, y, width, y+height/24+1,
                               fill="#101216" if stripe % 2 else "#121417", outline="")
        c.create_polygon(0, 0, width*.18, 0, width*.29, height*.27, width*.14, height*.58,
                         0, height*.67, fill="#17191b", outline="#29251f", width=2)
        c.create_polygon(width, 0, width*.82, 0, width*.71, height*.27,
                         width*.86, height*.58, width, height*.67,
                         fill="#17191b", outline="#29251f", width=2)
        # Gold seams in the cave rock and old structural beams.
        for index in range(6):
            yy = height*(.12+index*.085)
            c.create_line(0, yy, width*.16, yy+height*.08, fill="#4c371b", width=2)
            c.create_line(width, yy, width*.84, yy+height*.08, fill="#4c371b", width=2)
        c.create_line(width*.08, 0, width*.08, height*.54, fill="#35302a", width=9)
        c.create_line(width*.92, 0, width*.92, height*.54, fill="#35302a", width=9)
        c.create_line(width*.08, height*.1, width*.92, height*.1, fill="#39342b", width=8)
        c.create_line(width*.08, height*.12, width*.92, height*.12, fill="#72562b", width=2)
        gear_radius = min(62, width*.04)
        for center_x in (width*.07, width*.93):
            center_y = height*.66
            c.create_oval(center_x-gear_radius, center_y-gear_radius,
                          center_x+gear_radius, center_y+gear_radius,
                          fill="#18191a", outline="#66502b", width=5)
            c.create_oval(center_x-gear_radius*.78, center_y-gear_radius*.78,
                          center_x+gear_radius*.78, center_y+gear_radius*.78,
                          fill="#202123", outline="#8a672f", width=2)
            for tooth in range(10):
                angle = math.tau*tooth/10
                inner_x = center_x+math.cos(angle)*gear_radius*.25
                inner_y = center_y+math.sin(angle)*gear_radius*.25
                outer_x = center_x+math.cos(angle)*gear_radius*.69
                outer_y = center_y+math.sin(angle)*gear_radius*.69
                c.create_line(inner_x, inner_y, outer_x, outer_y,
                              fill="#765b2e", width=4, capstyle="round")
                bolt_x = center_x+math.cos(angle)*gear_radius*.9
                bolt_y = center_y+math.sin(angle)*gear_radius*.9
                c.create_oval(bolt_x-2, bolt_y-2, bolt_x+2, bolt_y+2,
                              fill=LIGHT_GOLD, outline="")
            c.create_oval(center_x-gear_radius*.2, center_y-gear_radius*.2,
                          center_x+gear_radius*.2, center_y+gear_radius*.2,
                          fill="#8d672a", outline=LIGHT_GOLD, width=2)
        for i in range(30):
            x = (i*7919 % 997)/997*width
            y = (i*3571 % 991)/991*height
            r = 1 if i % 4 else 2
            c.create_oval(x-r, y-r, x+r, y+r, fill="#8b7042" if i % 3 else "#c2a05a", outline="")

        c.create_text(width/2, 23, text="THE GOLDEN SEAM", fill=LIGHT_GOLD,
                      font=("Segoe UI", 14, "bold"))
        c.create_text(width/2, 43, text="THE TREASURE BENEATH", fill="#9a8965",
                      font=("Segoe UI", 8, "bold"))
        if self.engine.bonus_active:
            self._draw_bonus_hud(c, width)

        reserve_top = 96 if self.engine.bonus_active else 75
        cell_w = min(142, max(80, (width-190)/6))
        cell_h = min(96, max(48, (height-reserve_top-53)/5))
        gap_x, gap_y = 8, 7
        grid_w = 6*cell_w+5*gap_x
        grid_h = 5*cell_h+4*gap_y
        x0 = (width-grid_w)/2
        y0 = reserve_top + max(0, (height-reserve_top-grid_h-25)/2)
        self.board_geometry = (x0, y0, cell_w, cell_h, gap_x, gap_y)

        c.create_rectangle(x0-18, y0-14, x0+grid_w+18, y0+grid_h+14,
                           fill="#111315", outline="#392f20", width=7)
        c.create_rectangle(x0-13, y0-10, x0+grid_w+13, y0+grid_h+10,
                           fill="#1c1b19", outline="#b68a3c", width=2)
        c.create_line(x0-11, y0-7, x0+grid_w+11, y0-7, fill="#f0ca70", width=1)
        c.create_line(x0-11, y0+grid_h+7, x0+grid_w+11, y0+grid_h+7, fill="#76501d", width=2)
        for col in range(6):
            cx = x0+col*(cell_w+gap_x)+cell_w/2
            c.create_oval(cx-3, y0-13, cx+3, y0-7, fill=LIGHT_GOLD, outline="")
            c.create_oval(cx-3, y0+grid_h+7, cx+3, y0+grid_h+13, fill=DARK_GOLD, outline="")

        symbols = board or getattr(self, "display_board", None) or self._idle_board()
        highlight = highlight or set()
        rune_values = rune_values or self.rune_display
        # Tile backing pass.
        for reel in range(6):
            for row in range(5):
                x = x0+reel*(cell_w+gap_x)
                y = y0+row*(cell_h+gap_y)+fall_offset
                active = (reel, row) in highlight
                c.create_rectangle(x+2, y+4, x+cell_w+2, y+cell_h+4,
                                   fill="#080909", outline="")
                c.create_rectangle(x, y, x+cell_w, y+cell_h,
                                   fill="#211f1c" if active else "#191a1b",
                                   outline="#f6d68b" if active else "#4a4337", width=3 if active else 1)
                c.create_rectangle(x+4, y+4, x+cell_w-4, y+cell_h-4,
                                   fill="#202123", outline="#302a20", width=1)
        # Winning paths run behind the symbols, over the steel tiles.
        for index, path in enumerate(paths or []):
            points = self._line_points(path, x0, y0, cell_w, cell_h, gap_x, gap_y, fall_offset)
            coords = self._partial_line(points, line_progress)
            if len(coords) >= 4:
                c.create_line(*coords, fill="#3e2d17", width=13, smooth=True,
                              capstyle="round", joinstyle="round")
                c.create_line(*coords, fill="#e2ac48" if index % 2 == 0 else "#75c69d",
                              width=6, smooth=True, capstyle="round", joinstyle="round")
                c.create_line(*coords, fill="#fff2bd", width=2, smooth=True,
                              capstyle="round", joinstyle="round")
        # Symbol art pass.
        for reel in range(6):
            for row in range(5):
                symbol = symbols[reel][row]
                x = x0+reel*(cell_w+gap_x)
                y = y0+row*(cell_h+gap_y)+fall_offset
                self._draw_symbol(c, symbol, x, y, cell_w, cell_h,
                                  rune_values.get((reel, row)))
        if overlay:
            self._draw_toast(c, width, height, overlay, overlay_color)

    def _draw_bonus_hud(self, canvas, width: int) -> None:
        canvas.create_rectangle(width/2-280, 57, width/2+280, 80,
                                fill="#211b12", outline="#bd8c38", width=1)
        canvas.create_text(width/2, 68,
                           text=(f"FORGE MULTIPLIER  ×{self.display_multiplier}"
                                 f"   ·   {self.engine.bonus_spins_remaining} FREE SPINS"
                                 f"   ·   BONUS WIN  {money(self.display_bonus_pool_cents)}"),
                           fill=LIGHT_GOLD, font=("Segoe UI", 9, "bold"))

    def _draw_symbol(self, c, symbol: str, x: float, y: float, w: float,
                     h: float, rune_value: int | None = None) -> None:
        meta = config.SYMBOLS[symbol]
        cx, cy = x+w/2, y+h*.43
        radius = min(w, h)*.26
        color = meta["color"]
        c.create_oval(cx-radius-3, cy-radius-3, cx+radius+3, cy+radius+3,
                      fill="#141516", outline="#76613c" if symbol in ("CROWN", "PICKAXE", "WILD", "SCATTER", "RUNE") else "#393a39", width=2)
        if symbol == "CROWN":
            points = [cx-radius, cy+radius*.55, cx-radius*.78, cy-radius*.7,
                      cx-radius*.22, cy-radius*.1, cx, cy-radius,
                      cx+radius*.28, cy-radius*.05, cx+radius*.8, cy-radius*.68,
                      cx+radius, cy+radius*.55]
            c.create_polygon(*points, fill="#d4a64c", outline=LIGHT_GOLD, width=2)
            c.create_rectangle(cx-radius, cy+radius*.45, cx+radius, cy+radius*.75,
                               fill="#8c6423", outline=LIGHT_GOLD, width=1)
            for dx in (-.6, 0, .6):
                c.create_oval(cx+dx*radius-2, cy+radius*.38-2, cx+dx*radius+2, cy+radius*.38+2,
                              fill="#651f29", outline=LIGHT_GOLD)
        elif symbol == "PICKAXE":
            c.create_line(cx-radius*.55, cy+radius*.85, cx+radius*.45, cy-radius*.85,
                          fill="#9b6b32", width=max(4, int(radius*.2)))
            c.create_line(cx-radius*.9, cy-radius*.55, cx-radius*.18, cy-radius*.95,
                          cx+radius*.8, cy-radius*.57, fill="#e7c576", width=max(5, int(radius*.19)),
                          smooth=True, capstyle="round", joinstyle="round")
            c.create_line(cx-radius*.7, cy-radius*.53, cx+radius*.65, cy-radius*.51,
                          fill="#76501d", width=2)
        elif symbol in ("DIAMOND", "RUBY", "EMERALD"):
            if symbol == "EMERALD":
                points = [cx-radius*.55, cy-radius, cx+radius*.55, cy-radius,
                          cx+radius, cy-radius*.2, cx+radius*.58, cy+radius*.82,
                          cx-radius*.58, cy+radius*.82, cx-radius, cy-radius*.2]
            else:
                points = [cx-radius, cy-radius*.25, cx-radius*.48, cy-radius,
                          cx+radius*.48, cy-radius, cx+radius, cy-radius*.25,
                          cx, cy+radius]
            c.create_polygon(*points, fill="#287d8e" if symbol == "DIAMOND" else "#772c38" if symbol == "RUBY" else "#17664e",
                             outline=color, width=2)
            c.create_line(cx-radius*.5, cy-radius*.8, cx, cy+radius*.7,
                          cx+radius*.5, cy-radius*.8, fill=color, width=1)
            c.create_line(cx-radius*.9, cy-radius*.2, cx+radius*.9, cy-radius*.2,
                          fill=color, width=1)
            c.create_polygon(cx-radius*.4, cy-radius*.8, cx, cy-radius*.2,
                             cx+radius*.4, cy-radius*.8, fill="#ffffff", outline="")
        elif symbol == "WILD":
            c.create_oval(cx-radius*.6, cy-radius*.8, cx+radius*.6, cy+radius*.7,
                          fill="#49361b", outline=LIGHT_GOLD, width=2)
            c.create_polygon(cx-radius*.65, cy-radius*.2, cx-radius*.45, cy-radius,
                             cx+radius*.45, cy-radius, cx+radius*.65, cy-radius*.2,
                             fill="#d4a64c", outline=LIGHT_GOLD, width=2)
            c.create_oval(cx-radius*.26, cy-radius*.25, cx+radius*.26, cy+radius*.25,
                          fill="#fff2ba", outline="#fff8df", width=1)
        elif symbol == "SCATTER":
            c.create_arc(cx-radius, cy-radius, cx+radius, cy+radius*.9, start=0, extent=180,
                         style="arc", outline="#d9ad54", width=5)
            c.create_line(cx-radius, cy, cx-radius, cy+radius*.85,
                          cx+radius, cy+radius*.85, cx+radius, cy,
                          fill="#9a6f2c", width=4)
            c.create_line(cx, cy-radius*.65, cx, cy+radius*.7, fill=LIGHT_GOLD, width=2)
            c.create_oval(cx-5, cy-5, cx+5, cy+5, fill=LIGHT_GOLD, outline="")
        elif symbol == "RUNE":
            c.create_polygon(cx, cy-radius, cx+radius*.8, cy-radius*.55,
                             cx+radius*.65, cy+radius*.65, cx, cy+radius,
                             cx-radius*.65, cy+radius*.65, cx-radius*.8, cy-radius*.55,
                             fill="#393023", outline=LIGHT_GOLD, width=2)
            c.create_text(cx, cy, text="ᚱ", fill=LIGHT_GOLD, font=("Segoe UI Symbol", int(radius*1.1), "bold"))
        else:
            c.create_text(cx, cy, text=meta["glyph"], fill=color,
                          font=("Georgia", int(radius*1.45), "bold"))
            c.create_line(cx-radius*.52, cy+radius*.72, cx+radius*.52, cy+radius*.72,
                          fill="#76613c", width=1)
        label = f"+{rune_value}" if symbol == "RUNE" and rune_value is not None else meta["short"]
        if symbol != "RUNE" or rune_value is None:
            c.create_text(cx, y+h*.82, text=label, fill="#cfc6b4" if meta["tier"] == "card" else color,
                          font=("Segoe UI", max(7, int(h*.10)), "bold"))
        else:
            c.create_rectangle(cx-radius*.55, cy+radius*.35, cx+radius*.55, cy+radius*.76,
                               fill="#111216", outline="#edcf78", width=1)
            c.create_text(cx, cy+radius*.55, text=label, fill=LIGHT_GOLD,
                          font=("Segoe UI", max(8, int(h*.11)), "bold"))

    def _draw_toast(self, canvas, width: int, height: int, text: str, color: str) -> None:
        y = height-26
        canvas.create_rectangle(width/2-260, y-15, width/2+260, y+15,
                                fill="#111315", outline="#7c602d", width=1)
        canvas.create_text(width/2, y, text=text, fill=color,
                           font=("Segoe UI", 10, "bold"))

    @staticmethod
    def _line_points(path, x0, y0, cell_w, cell_h, gap_x, gap_y, offset=0):
        return [(x0+col*(cell_w+gap_x)+cell_w/2,
                 y0+row*(cell_h+gap_y)+cell_h/2+offset) for col, row in path]

    @staticmethod
    def _partial_line(points, progress: float) -> list[float]:
        if len(points) < 2:
            return []
        traveled = max(0, min(len(points)-1, progress*(len(points)-1)))
        complete = int(traveled)
        result = [points[0]]
        for index in range(complete):
            result.append(points[index+1])
        if complete < len(points)-1:
            portion = traveled-complete
            x1, y1 = points[complete]
            x2, y2 = points[complete+1]
            result.append((x1+(x2-x1)*portion, y1+(y2-y1)*portion))
        return [value for point in result for value in point]

    def _idle_board(self):
        order = list(config.PAYTABLE)
        return [[order[(reel*3+row*2) % len(order)] for row in range(config.ROWS)]
                for reel in range(config.REELS)]

    def _representative_paths(self, wins: list[WayWin]) -> list[list[tuple[int, int]]]:
        paths = []
        for win in wins[:5]:
            by_reel: dict[int, list[int]] = {}
            for reel, row in win.positions:
                by_reel.setdefault(reel, []).append(row)
            path = [(reel, sorted(by_reel[reel])[index % len(by_reel[reel])])
                    for index, reel in enumerate(sorted(by_reel))]
            if len(path) >= 3:
                paths.append(path)
        return paths

    def _start_spin_visual(self, event: SpinOutcome, on_done) -> None:
        self.phase = "SPINNING" if event.kind == "paid" else "FREE_SPIN_RESOLVING"
        self.audio.play("spin")
        frames = 7 if self.settings["turbo"] else 15

        def animate(frame=0):
            if not self.root.winfo_exists():
                return
            stop_before = 6 if frame >= frames-1 else max(0, min(6, round(frame*6/(frames-1))))
            display = []
            for reel in range(config.REELS):
                if frame >= frames-1 or reel < stop_before:
                    display.append(event.initial_board[reel])
                else:
                    display.append([self.visual_rng.choice(list(config.SYMBOLS))
                                    for _ in range(config.ROWS)])
            self.draw_board(display)
            if self.stop_requested or frame >= frames-1:
                self.stop_requested = False
                self.draw_board(event.initial_board, rune_values=self._rune_values_for_event(event))
                on_done()
            else:
                delay = 28 if self.settings["turbo"] else 70 if self.settings["reduced_animations"] else 110
                self.root.after(self.animation_delay(delay),
                                lambda: animate(frame+1))

        animate()

    def _rune_values_for_event(self, event: SpinOutcome) -> dict[tuple[int, int], int]:
        return {position: value for position, value in zip(event.rune_positions, event.rune_values)}

    def _present_pending(self) -> None:
        event = self.pending_event
        if event is None:
            self._render()
            return
        if event.kind == "free":
            self.display_multiplier = event.multiplier_before
            self.display_bonus_pool_cents = max(0, self.engine.bonus_pool_cents-event.total_payout_cents)
        self._start_spin_visual(event, lambda: self._present_runes_then_cascades(event))

    def _present_runes_then_cascades(self, event: SpinOutcome) -> None:
        rune_values = self._rune_values_for_event(event)
        self.rune_display = rune_values
        if event.rune_values:
            self.audio.play("rune")
            before = self.display_multiplier
            self.display_multiplier = min(config.MAX_MULTIPLIER,
                                          before+min(config.RUNE_MAX_PER_SPIN, sum(event.rune_values)))
            self.phase = "WIN_PRESENTATION"
            gain = self.display_multiplier-before
            self._set_toast(f"RUNE ZEBRANE  +{gain} MULTIPLIER  ·  ×{before} → ×{self.display_multiplier}", LIGHT_GOLD)
            self.draw_board(event.initial_board, rune_values=rune_values)
            self.root.after(self.presentation_pause(750),
                            lambda: self._present_retrigger_or_cascade(event))
        else:
            self._present_retrigger_or_cascade(event)

    def _present_retrigger_or_cascade(self, event: SpinOutcome) -> None:
        if event.retrigger_awarded:
            self.audio.play("retrigger")
            self._set_toast(f"+{event.retrigger_awarded} FREE SPINS · BONUS EXTENDED", LIGHT_GOLD)
            self.draw_board(event.initial_board, overlay=self.toast_text, overlay_color=LIGHT_GOLD)
            delay = self.presentation_pause(950)
            self.root.after(delay, lambda: self._present_cascade(event, 0))
        else:
            self._present_cascade(event, 0)

    def _present_cascade(self, event: SpinOutcome, index: int) -> None:
        if index >= len(event.cascades):
            self.rune_display = {}
            if event.max_win:
                self._set_toast("MAX WIN · LIMIT 5000×", LIGHT_GOLD)
                self.audio.play("max_win")
            elif event.bonus_started:
                self._set_toast(f"SCATTER BONUS · +{event.bonus_started['spins']} FREE SPINS",
                                LIGHT_GOLD)
                self.audio.play("scatter")
            elif event.kind == "free":
                self._set_toast(f"BONUS SPIN · +{money(event.total_payout_cents)}", LIGHT_GOLD)
            else:
                self._set_toast(f"SPIN WIN  +{money(event.total_payout_cents)}" if event.total_payout_cents
                                else "NO WIN · THE VEIN IS QUIET", LIGHT_GOLD if event.total_payout_cents else MUTED)
            self.draw_board(event.resolved_board, overlay=self.toast_text, overlay_color=self.toast_color)
            delay = self.presentation_pause(1300 if event.total_payout_cents else 1150)
            self.root.after(delay, lambda: self._finalize_pending(event))
            return

        cascade = event.cascades[index]
        if event.kind == "free":
            if index > 0 and cascade.multiplier > event.cascades[index-1].multiplier:
                self.audio.play("multiplier")
            self.display_multiplier = cascade.multiplier
            self.display_bonus_pool_cents += cascade.payout_cents
        positions = {position for win in cascade.wins for position in win.positions}
        paths = self._representative_paths(cascade.wins)
        win_labels = " · ".join(f"{config.SYMBOLS[win.symbol]['short']} {win.columns} COL · {win.ways:,} WAYS"
                                for win in cascade.wins[:3]).replace(",", " ")
        if event.kind == "free":
            self.audio.play("win")
            self._set_toast(f"CASCADE {index+1}  +{money(cascade.payout_cents)}  ·  ×{cascade.multiplier}  ·  {win_labels}",
                            LIGHT_GOLD)
        else:
            self.audio.play("win")
            self._set_toast(f"WIN  +{money(cascade.payout_cents)}  ·  {win_labels}", LIGHT_GOLD)

        frame_count = 6 if self.settings["turbo"] else 12 if self.settings["reduced_animations"] else 24

        def trace(frame=0):
            if not self.root.winfo_exists():
                return
            progress = min(1, frame/frame_count)
            self.draw_board(cascade.board, highlight=positions, paths=paths,
                            line_progress=progress, overlay=f"+{money(cascade.payout_cents)}",
                            overlay_color=LIGHT_GOLD)
            if frame < frame_count:
                frame_delay = 18 if self.settings["turbo"] else 34 if self.settings["reduced_animations"] else 42
                self.root.after(self.animation_delay(frame_delay),
                                lambda: trace(frame+1))
            else:
                self.root.after(self.presentation_pause(850),
                                lambda: self._animate_cascade_drop(event, index, cascade))

        trace()

    def _animate_cascade_drop(self, event: SpinOutcome, index: int, cascade) -> None:
        if cascade.board_after is None:
            self.root.after(self.presentation_pause(500),
                            lambda: self._present_cascade(event, index+1))
            return
        self.audio.play("cascade")
        x0, y0, cell_w, cell_h, gap_x, gap_y = self.board_geometry
        frames = 4 if self.settings["turbo"] else 6 if self.settings["reduced_animations"] else 10

        def fall(frame=0):
            progress = frame/frames
            offset = -cell_h*(1-progress)*.55
            self.draw_board(cascade.board_after, fall_offset=offset,
                            overlay="GOLD DUST CASCADE", overlay_color=GOLD)
            if frame < frames:
                frame_delay = 18 if self.settings["turbo"] else 34 if self.settings["reduced_animations"] else 48
                self.root.after(self.animation_delay(frame_delay),
                                lambda: fall(frame+1))
            else:
                self.root.after(self.presentation_pause(420),
                                lambda: self._present_cascade(event, index+1))

        fall()

    def _finalize_pending(self, event: SpinOutcome) -> None:
        if self.pending_event is None:
            return
        self.last_win_cents = event.total_payout_cents
        if event.kind == "paid":
            self._set_wallet_cents(self.wallet_cents + event.total_payout_cents)
        elif event.bonus_finished:
            self._set_wallet_cents(self.wallet_cents + event.bonus_payout_cents)
        if self.engine.bonus_active:
            self.display_multiplier = self.engine.bonus_multiplier
            self.display_bonus_pool_cents = self.engine.bonus_pool_cents
        self.pending_event = None
        self._save_state()
        self._render()

        if event.kind == "paid" and event.bonus_started:
            self.auto_remaining = 0
            self.auto_free_running = False
            self._show_bonus_intro(event.bonus_started)
            return
        if event.kind == "free" and event.bonus_finished:
            self.auto_free_running = False
            self.free_auto_paused = False
            self._show_bonus_summary(event.bonus_summary)
            return
        if event.kind == "free" and self.engine.bonus_active:
            if self.auto_free_running or (self.settings["auto_free_spins"] and not self.free_auto_paused):
                self.root.after(self.presentation_pause(1100), self._continue_free_automatic)
            else:
                self.phase = "FREE_SPIN_READY"
                self._set_toast("FREE SPIN READY · PRESS SPIN TO CONTINUE", LIGHT_GOLD)
                self._render()
            self._save_state()
            return
        if event.kind == "paid" and event.total_payout_cents >= event.bet_cents * 5:
            self._show_win_celebration(event.total_payout_cents, event.bet_cents,
                                       lambda: self._finish_paid_flow(),
                                       label_override="MAX WIN · LIMIT 5000×" if event.max_win else None,
                                       max_win=event.max_win)
            return
        self._finish_paid_flow()

    def _finish_paid_flow(self) -> None:
        if self.auto_remaining > 0:
            self.auto_remaining -= 1
            if self.auto_remaining:
                self.root.after(self.presentation_pause(1100), self._continue_paid_automatic)
            else:
                self._set_toast("AUTO COMPLETE", MUTED)
        self.phase = "IDLE" if self.wallet_cents >= self.bet_cents else "GAME_OVER"
        self._render()

    def _show_bonus_intro(self, info: dict[str, Any]) -> None:
        self.free_auto_paused = False
        self.phase = "BONUS_INTRO"
        self.audio.play("bonus")
        self._set_toast("THE GOLDEN FORGE IS OPENING", LIGHT_GOLD)
        self.draw_board(overlay=f"THE GOLDEN FORGE   ·   {info['spins']} FREE SPINS   ·   ×{info['multiplier']}",
                        overlay_color=LIGHT_GOLD)
        self._render_controls_only()
        duration = self.presentation_pause(1800)
        self.root.after(duration, self._enter_bonus)

    def _continue_paid_automatic(self) -> None:
        if self.auto_remaining > 0 and not self.pending_event and not self.engine.bonus_active:
            self._start_paid_spin()

    def _continue_free_automatic(self) -> None:
        if not self.engine.bonus_active or self.pending_event:
            return
        if self.auto_free_running or (self.settings["auto_free_spins"] and not self.free_auto_paused):
            self._start_free_spin()
        else:
            self.phase = "FREE_SPIN_READY"
            self._set_toast("FREE SPIN READY · PRESS SPIN TO CONTINUE", LIGHT_GOLD)
            self._render()

    def _enter_bonus(self) -> None:
        if not self.engine.bonus_active:
            self.phase = "IDLE"
            self._render()
            return
        if self.settings["auto_free_spins"]:
            self.auto_free_running = True
            self._start_free_spin()
        else:
            self.phase = "FREE_SPIN_READY"
            self._set_toast("THE GOLDEN FORGE · FREE SPIN READY", LIGHT_GOLD)
            self._render()

    def _show_bonus_summary(self, summary: dict[str, Any] | None) -> None:
        if not summary:
            self.phase = "IDLE"
            self._render()
            return
        self.phase = "BONUS_SUMMARY"
        amount = int(summary["payout_cents"])
        base_bet = max(1, int(summary["base_bet_cents"]))
        ratio = amount/base_bet
        tiers = [(250, "LEGENDARY BONUS WIN", "#ffe08a"),
                 (100, "SUPER MEGA BONUS WIN", "#f4c57c"),
                 (50, "MEGA BONUS WIN", "#df8b62"),
                 (20, "BIG BONUS WIN", "#70c3a0"),
                 (5, "MINI BONUS WIN", "#9cc88a")]
        label, color = "THE GOLDEN FORGE COMPLETE", LIGHT_GOLD
        if summary.get("max_win"):
            label, color = "MAX WIN · THE VAULT IS YOURS", "#ffe08a"
        else:
            for threshold, tier, tier_color in tiers:
                if ratio >= threshold:
                    label, color = tier, tier_color
                    break
        self._set_toast(label, color)
        self.draw_board(overlay=f"{label}   ·   +{money(amount)}   ·   ×{summary['multiplier']}",
                        overlay_color=color)
        self._show_win_celebration(
            amount, base_bet, label_override=label,
            subtitle=f"{summary['spins_played']} SPINS PLAYED · FINAL ×{summary['multiplier']}",
            max_win=bool(summary.get("max_win")),
        )

    def _show_center_card(self, text: str, color: str, on_close=None) -> None:
        self.center_card_callback = on_close
        self.stage.delete("center-card")
        width, height = self.stage.winfo_width(), self.stage.winfo_height()
        self.stage.create_rectangle(width/2-275, height/2-115, width/2+275, height/2+115,
                                    fill="#121315", outline="#d4a64c", width=3, tags="center-card")
        self.stage.create_rectangle(width/2-265, height/2-105, width/2+265, height/2+105,
                                    outline="#604822", width=1, tags="center-card")
        self.stage.create_text(width/2, height/2, text=text, fill=color,
                               font=("Segoe UI", 16, "bold"), justify="center", tags="center-card")

    def _show_win_celebration(self, amount: int, bet: int, on_close=None,
                              label_override: str | None = None, subtitle: str | None = None,
                              max_win: bool = False) -> None:
        tiers = [(250, "LEGENDARY WIN", "#ffe08a", 300),
                 (100, "SUPER MEGA WIN", "#f4c57c", 270),
                 (50, "MEGA WIN", "#df8b62", 240),
                 (20, "BIG WIN", "#70c3a0", 210),
                 (5, "NICE WIN", "#9cc88a", 170)]
        ratio = amount / max(1, bet)
        if label_override:
            label = label_override
            color = "#ffe08a" if max_win or ratio >= 250 else next(
                (tint for threshold, _title, tint, _card_size in tiers if ratio >= threshold),
                LIGHT_GOLD)
            size = max(170, min(300, 170 + int(min(ratio, 250)/250*130)))
        else:
            label, color, size = next((title, tint, card_size) for threshold, title, tint, card_size in tiers
                                      if ratio >= threshold)
        self.phase = "WIN_PRESENTATION"
        self.audio.play("max_win" if max_win or ratio >= 5000 else "legendary_win" if ratio >= 250 else
                        "mega_win" if ratio >= 50 else "big_win" if ratio >= 20 else "win")
        canvas = self.stage
        canvas.delete("center-card")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if ratio >= 50:
            canvas.create_rectangle(0, 0, width, height, fill="#08090b", stipple="gray50",
                                    outline="", tags="center-card")
        left, top = width/2-size, height/2-104
        right, bottom = width/2+size, height/2+104
        border = canvas.create_rectangle(left, top, right, bottom, fill="#121315",
                                         outline=color, width=3, tags="center-card")
        canvas.create_rectangle(left+9, top+9, right-9, bottom-9, outline="#604822",
                                width=1, tags="center-card")
        canvas.create_text(width/2, top+37, text=label, fill=color,
                           font=("Segoe UI", 16 if ratio < 100 else 20, "bold"), tags="center-card")
        amount_text = canvas.create_text(width/2, height/2+29, text="+0,00 zł", fill=TEXT,
                                         font=("Segoe UI", 25 if ratio < 50 else 30, "bold"),
                                         tags="center-card")
        if subtitle:
            canvas.create_text(width/2, height/2+62, text=subtitle, fill=MUTED,
                               font=("Segoe UI", 8, "bold"), tags="center-card")
        canvas.create_text(width/2, bottom-20, text=f"{ratio:.1f}× STAWKA",
                           fill=MUTED, font=("Segoe UI", 9, "bold"), tags="center-card")
        # A few restrained gold sparks frame larger wins without obscuring the reels.
        spark_ids = []
        spark_count = 0 if ratio < 20 else (8 if ratio < 100 else 16)
        for index in range(spark_count):
            px = width/2 + ((index*83) % max(1, size*2)) - size
            py = height/2 + ((index*47) % 220) - 110
            radius = 2 + index % 3
            spark_ids.append(canvas.create_oval(px-radius, py-radius, px+radius, py+radius,
                                                fill=color, outline="", tags="center-card"))
        count_frames = 8 if self.settings["turbo"] else 12 if self.settings["reduced_animations"] else 16
        def count_up(frame=0):
            if not canvas.winfo_exists():
                return
            progress = min(1.0, frame/count_frames)
            shown = round(amount*progress)
            canvas.itemconfigure(amount_text, text=f"+{money(shown)}")
            pulse = 3 if frame % 2 else 1
            canvas.itemconfigure(border, width=pulse+2)
            for index, item in enumerate(spark_ids):
                canvas.itemconfigure(item, state="normal" if (frame+index) % 3 else "hidden")
            if frame < count_frames:
                delay = 18 if self.settings["turbo"] else 32 if self.settings["reduced_animations"] else 38
                self.root.after(self.animation_delay(delay), lambda: count_up(frame+1))
            else:
                self.center_card_callback = on_close
                hold = 350 if self.settings["turbo"] else 800 if self.settings["reduced_animations"] else 1100
                if ratio >= 50 and not self.settings["turbo"]:
                    hold = 1600 if not self.settings["reduced_animations"] else 1000
                self.root.after(self.animation_delay(hold), self._close_center_card)
        count_up()

    def _close_center_card(self) -> None:
        self.stage.delete("center-card")
        callback = getattr(self, "center_card_callback", None)
        self.center_card_callback = None
        if callback:
            callback()
            return
        self.phase = ("FREE_SPIN_READY" if self.engine.bonus_active else
                      "IDLE" if self.wallet_cents >= self.bet_cents else "GAME_OVER")
        self._render()

    def _render_controls_only(self) -> None:
        self._render()

    def spin(self) -> None:
        if self.phase not in ("IDLE", "FREE_SPIN_READY", "GAME_OVER") or self.pending_event:
            return
        if self.engine.bonus_active:
            self.free_auto_paused = False
            self._start_free_spin()
        else:
            self._start_paid_spin()

    def _start_paid_spin(self) -> None:
        if self.pending_event or self.engine.bonus_active:
            return
        if self.wallet_cents < self.bet_cents:
            self.phase = "GAME_OVER"
            self._set_toast("NOT ENOUGH FUNDS FOR THIS BET", MUTED)
            self._render()
            return
        self._set_wallet_cents(self.wallet_cents-self.bet_cents)
        self.pending_event = self.engine.play_paid_spin(self.bet_cents)
        self.phase = "SPINNING"
        self._save_state()
        self._render()
        self._present_pending()

    def _start_free_spin(self) -> None:
        if self.pending_event or not self.engine.bonus_active:
            return
        self.pending_event = self.engine.play_free_spin()
        self.phase = "FREE_SPIN_RESOLVING"
        self._save_state()
        self._render()
        self._present_pending()

    def start_auto(self, count: int) -> None:
        if (not self.settings["auto_paid_spins"] or self.engine.bonus_active or self.pending_event or
                self.phase not in ("IDLE", "GAME_OVER")):
            return
        if self.wallet_cents < self.bet_cents:
            self._set_toast("NOT ENOUGH FUNDS FOR AUTO", MUTED)
            return
        self.auto_remaining = int(count)
        self._set_toast(f"AUTO ×{count} STARTED · STOP TO HALT", LIGHT_GOLD)
        self._start_paid_spin()

    def stop_auto(self) -> None:
        if self.engine.bonus_active:
            self.auto_free_running = False
            self.free_auto_paused = True
            if self.pending_event is None:
                self.phase = "FREE_SPIN_READY"
                self._set_toast("AUTO FREE SPINS STOPPED · PRESS FREE SPIN TO CONTINUE", LIGHT_GOLD)
            else:
                self._set_toast("AUTO FREE SPINS STOPPED · CURRENT SPIN WILL FINISH", LIGHT_GOLD)
        else:
            self.auto_remaining = 0
            stopped_reel = self.phase == "SPINNING"
            if stopped_reel:
                self.stop_requested = True
                self.audio.play("stop")
            self._set_toast("SPIN STOPPED · RESULT REVEALED" if stopped_reel
                            else "AUTO STOPPED · CURRENT SPIN WILL FINISH", MUTED)
        self._save_state()
        self._render()

    def stop_reel_animation(self, _event=None):
        if self.phase == "SPINNING":
            self.stop_requested = True
            self.audio.play("stop")
        return "break"

    def buy_bonus(self, variant: str) -> None:
        if self.engine.bonus_active or self.pending_event or self.phase not in ("IDLE", "GAME_OVER"):
            return
        if not self.settings["bonus_buy_enabled"]:
            return
        spec = config.BONUS_BUYS[variant]
        cost = self.bet_cents*spec["cost_multiplier"]
        if self.wallet_cents < cost:
            self._set_toast("NOT ENOUGH FUNDS FOR BONUS BUY", MUTED)
            self._render()
            return
        confirmed = messagebox.askyesno(
            spec["label"],
            f"{spec['label']}\n\nCena: {money(cost)}\nStawka: {money(self.bet_cents)}\n"
            f"Darmowe spiny: {spec['spins']}\nPoczątkowy mnożnik: ×{spec['multiplier']}\n\nUruchomić bonus?",
            parent=self.root,
        )
        if not confirmed:
            return
        actual_cost = self.engine.start_bonus_buy(self.bet_cents, variant)
        self._set_wallet_cents(self.wallet_cents-actual_cost)
        self.last_win_cents = 0
        self._save_state()
        self._render()
        self._show_bonus_intro({"spins": spec["spins"], "multiplier": spec["multiplier"]})

    def step_bet(self, delta: int) -> None:
        if self.engine.bonus_active or self.pending_event or self.phase not in ("IDLE", "GAME_OVER"):
            return
        index = config.BET_STEPS_CENTS.index(self.bet_cents)
        index = max(0, min(len(config.BET_STEPS_CENTS)-1, index+delta))
        self.bet_cents = config.BET_STEPS_CENTS[index]
        self._save_state()
        self._render()

    def choose_bet(self, _event=None) -> None:
        if self.engine.bonus_active or self.pending_event:
            self._render()
            return
        selected = self.bet_combo.current()
        if 0 <= selected < len(config.BET_STEPS_CENTS):
            self.bet_cents = config.BET_STEPS_CENTS[selected]
            self._save_state()
            self._render()

    def _save_state(self) -> None:
        self.casino.save_game_state("golden_seam", {
            "version": 1,
            "engine": self.engine.state(),
            "bet_cents": self.bet_cents,
            "settings": self.settings,
            "pending_event": self.pending_event.to_dict() if self.pending_event else None,
            "last_win_cents": self.last_win_cents,
            "free_auto_paused": self.free_auto_paused,
        })

    def toggle_mute(self) -> None:
        self.settings["muted"] = not self.settings["muted"]
        self.audio.set_levels(muted=self.settings["muted"])
        self._save_state()
        self._render()

    def change_turbo(self) -> None:
        self.settings["turbo"] = bool(self.turbo_var.get())
        self._save_state()
        self._render()

    def show_settings(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("THE GOLDEN SEAM · Settings")
        window.configure(bg=BG)
        window.geometry("460x560")
        window.transient(self.root)
        window.grab_set()
        wrapper = tk.Frame(window, bg=BG)
        wrapper.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(wrapper, text="SETTINGS", bg=BG, fg=LIGHT_GOLD,
                 font=("Segoe UI", 19, "bold")).pack(anchor="w", pady=(0, 10))
        variables: dict[str, tk.Variable] = {}
        for key, label in (("music_volume", "Głośność muzyki"), ("effects_volume", "Głośność efektów")):
            row = tk.Frame(wrapper, bg=BG)
            row.pack(fill="x", pady=7)
            tk.Label(row, text=label, bg=BG, fg=TEXT, font=("Segoe UI", 10, "bold")).pack(anchor="w")
            variable = tk.IntVar(value=int(self.settings[key]))
            variables[key] = variable
            scale = tk.Scale(row, from_=0, to=100, orient="horizontal", variable=variable,
                             bg=BG, fg=TEXT, troughcolor="#403723", highlightthickness=0,
                             activebackground=LIGHT_GOLD, length=360)
            scale.pack(anchor="w")
            if key == "music_volume" and not self.audio.music_available:
                scale.config(state="disabled")
        if not self.audio.music_available:
            tk.Label(wrapper, text="Plik muzyki ambience nie jest dostępny w katalogu audio.",
                     bg=BG, fg="#d49873", font=("Segoe UI", 8), wraplength=390,
                     justify="left").pack(anchor="w", pady=(0, 5))
        speed_row = tk.Frame(wrapper, bg=BG)
        speed_row.pack(fill="x", pady=5)
        tk.Label(speed_row, text="Prędkość animacji", bg=BG, fg=TEXT,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        speed_value = tk.IntVar(value=int(self.settings["animation_speed"]))
        variables["animation_speed"] = speed_value
        tk.Scale(speed_row, from_=50, to=150, orient="horizontal", variable=speed_value,
                 bg=BG, fg=TEXT, troughcolor="#403723", highlightthickness=0,
                 activebackground=LIGHT_GOLD, length=360).pack(anchor="w")
        for key, label in (("muted", "Wycisz dźwięk"), ("turbo", "Tryb TURBO"),
                           ("reduced_animations", "Ograniczone animacje"),
                           ("auto_free_spins", "Automatycznie przechodź darmowe spiny"),
                           ("auto_paid_spins", "Włącz Auto w grze podstawowej"),
                           ("bonus_buy_enabled", "Włącz Bonus Buy")):
            variable = tk.BooleanVar(value=bool(self.settings[key]))
            variables[key] = variable
            tk.Checkbutton(wrapper, text=label, variable=variable, bg=BG, fg=TEXT,
                           activebackground=BG, activeforeground=LIGHT_GOLD,
                           selectcolor="#2b261d", font=("Segoe UI", 9)).pack(anchor="w", pady=2)
        def save_and_close():
            for key, variable in variables.items():
                self.settings[key] = variable.get()
            if not self.settings["auto_paid_spins"]:
                self.auto_remaining = 0
            self.turbo_var.set(bool(self.settings["turbo"]))
            self.audio.set_levels(effects_volume=int(self.settings["effects_volume"]),
                                  music_volume=int(self.settings["music_volume"]),
                                  muted=bool(self.settings["muted"]))
            self._save_state()
            self._render()
            window.destroy()
        tk.Button(wrapper, text="SAVE SETTINGS", command=save_and_close,
                  bg=GOLD, fg=BG, relief="flat", font=("Segoe UI", 10, "bold"),
                  padx=18, pady=9).pack(anchor="e", pady=(14, 0))

    def show_paytable(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("The Golden Seam · Paytable")
        window.geometry("850x690")
        window.configure(bg=BG)
        notebook = ttk.Notebook(window)
        notebook.pack(fill="both", expand=True, padx=12, pady=12)
        tabs = [("Symbole", self._paytable_symbols_text()),
                ("Zasady", self._paytable_rules_text()),
                ("Golden Forge", self._paytable_bonus_text()),
                ("Bonus Buy", self._paytable_buy_text())]
        for title, text in tabs:
            frame = tk.Frame(notebook, bg="#171819")
            notebook.add(frame, text=title)
            content = tk.Text(frame, bg="#171819", fg=TEXT, insertbackground=TEXT,
                              wrap="word", relief="flat", padx=20, pady=18,
                              font=("Segoe UI", 10), spacing1=4, spacing3=4)
            content.pack(fill="both", expand=True)
            content.insert("1.0", text)
            content.config(state="disabled")

    def _paytable_symbols_text(self) -> str:
        rows = ["THE GOLDEN SEAM · 6 BĘBNÓW × 5 RZĘDÓW",
                "Tabela pokazuje skalibrowane wypłaty gry podstawowej.",
                f"Podczas Golden Forge wypłaty symboli mają dodatkowy mnożnik ×{multiplier_text(config.BONUS_PAYOUT_FACTOR)}.",
                "Płatności dotyczą najdłuższego dopasowania od lewej strony. WILD zastępuje zwykły symbol.", ""]
        for symbol, pays in config.PAYTABLE.items():
            actual = "  ·  ".join(f"{columns}: ×{multiplier_text(payout)}"
                                  for columns, payout in pays.items())
            rows.append(f"{config.SYMBOLS[symbol]['name']}: {actual}")
        rows.extend(["", "Scatter uruchamia bonus, ale nie płaci w zwykłych kombinacjach.",
                     "Runa pojawia się wyłącznie w darmowych spinach i zwiększa mnożnik."])
        return "\n".join(rows)

    @staticmethod
    def _paytable_rules_text() -> str:
        return ("PLANSZA 6 × 5 · 15 625 MOŻLIWYCH POZYCJI\n\n"
                "Nie ma klasycznych linii. Symbol wygrywa, jeśli występuje na co najmniej trzech kolejnych bębnach od lewej.\n\n"
                "Dla każdego symbolu liczymy jego pozycje na kolejnych bębnach. Liczby pozycji mnożą się, dając liczbę Ways.\n"
                "Wygrana = stawka × mnożnik symbolu × (Ways / 5^liczba bębnów).\n\n"
                "Wygrywające pozycje są usuwane, symbole opadają, a puste pola wypełniają się z góry. Maksymalnie pięć dodatkowych kaskad.\n"
                "WILD może brać udział w kombinacjach kilku różnych symboli. Scatter nie jest zastępowany i nie znika w kaskadach.")

    @staticmethod
    def _paytable_bonus_text() -> str:
        return ("THE GOLDEN FORGE\n\n"
                "3 Scattery: 10 spinów ×2. 4: 14 ×3. 5: 18 ×4. 6+: 24 ×5.\n\n"
                "W każdej planszy darmowego spinu runy są zbierane przed pierwszą wypłatą. Wartości +1/+2/+3 mają wagi 75/20/5; łączny przyrost run ogranicza się do +4 na spin.\n"
                "Każda następna kaskada, która wygrywa, podnosi wspólny mnożnik o +1 przed jej wypłatą. Mnożnik trwa przez cały bonus, maksymalnie ×20.\n\n"
                "Retrigger: 3 Scattery +5, 4 +8, 5+ +12 darmowych spinów. Łącznie przyznane spiny mają limit 40.\n"
                "Wygrane są odkładane w puli bonusu i trafiają do salda po zakończeniu feature. Maksymalna wypłata to 5000× stawki bazowej.")

    @staticmethod
    def _paytable_buy_text() -> str:
        return ("STANDARD BONUS\nCena: 80× stawka. 10 darmowych spinów, mnożnik startowy ×2.\n\n"
                "SUPER BONUS\nCena: 180× stawka. 15 darmowych spinów, mnożnik startowy ×4.\n\n"
                "Oba zakupy uruchamiają ten sam silnik co bonus ze Scatterów. Cena jest pobierana raz po potwierdzeniu.")

    def show_info(self) -> None:
        messagebox.showinfo(
            "The Golden Seam · Zasady",
            "6 bębnów × 5 rzędów · 15 625 Ways to Win\n"
            "Kaskady · Wild · Scatter · runy · mnożnik bonusu do ×20\n"
            "Maks. 5 dodatkowych kaskad na spin · maks. 40 darmowych spinów · MAX WIN 5000× stawki bazowej\n\n"
            "Wszystkie środki są wirtualne, a slot korzysta ze wspólnego portfela kasyna.",
            parent=self.root,
        )

    def show_statistics(self) -> None:
        stats = self.engine.stats
        rtp = (100*stats.total_paid_cents/stats.total_staked_cents
               if stats.total_staked_cents else 0.0)
        avg_multiplier = (stats.multiplier_peak_total/stats.multiplier_peak_samples
                          if stats.multiplier_peak_samples else 0.0)
        content = (
            f"PAID SPINS                 {stats.paid_spins:,}\n"
            f"BASE GAME WINS             {stats.paid_wins:,}\n"
            f"FREE SPINS                 {stats.free_spins:,}\n"
            f"BONUS TRIGGERS             {stats.bonus_triggers:,}\n"
            f"BONUS BUYS                 {stats.bonus_buys:,}\n"
            f"RETRIGGERS                 {stats.retrigger_count:,}\n\n"
            f"TOTAL STAKED               {money(stats.total_staked_cents)}\n"
            f"TOTAL PAID                 {money(stats.total_paid_cents)}\n"
            f"BONUS PAID                 {money(stats.bonus_paid_cents)}\n"
            f"SESSION RTP                {rtp:.2f}%\n"
            f"LARGEST SPIN WIN           {money(stats.largest_win_cents)}\n"
            f"MAX WIN EVENTS             {stats.max_win_count:,}\n"
            f"AVERAGE BONUS MULTIPLIER   ×{avg_multiplier:.2f}\n"
        )
        window = tk.Toplevel(self.root)
        window.title("The Golden Seam · Statistics")
        window.geometry("530x500")
        window.configure(bg=BG)
        window.transient(self.root)
        tk.Label(window, text="SESSION STATISTICS", bg=BG, fg=LIGHT_GOLD,
                 font=("Segoe UI", 19, "bold")).pack(anchor="w", padx=24, pady=(22, 14))
        tk.Label(window, text=content, bg="#171819", fg=TEXT, justify="left",
                 font=("Consolas", 11), padx=20, pady=18).pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def toggle_fullscreen(self, _event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)
        self.fullscreen_button.config(text="⛶ WINDOW" if self.fullscreen else "⛶ FULLSCREEN")
        return "break"

    def exit_fullscreen(self, _event=None):
        if self.fullscreen:
            self.fullscreen = False
            self.root.attributes("-fullscreen", False)
            self.fullscreen_button.config(text="⛶ FULLSCREEN")
            return "break"

    def _start_music_if_available(self) -> None:
        if self.audio.music_available:
            self.audio.start_music()

    def close_app(self) -> None:
        self.auto_remaining = 0
        self.auto_free_running = False
        self._save_state()
        self.audio.stop_music()
        self.root.destroy()
        self.casino.return_to_lobby()
