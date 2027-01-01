import random
import tkinter as tk
from tkinter import messagebox

from blackjack import BG, GOLD, MUTED, WHITE, CHIPS
from audio_effects import play_effect
from loading_screen import show_loading_screen


BET_STEPS = [0.10, 0.20, 0.50, 1, 2, 5, 10, 25, 50, 100]
BONUS_BUY_MULTIPLIER = 12
FREE_SPIN_MULTIPLIER = 2
BONUS_WIN_TIERS = [
    (50, "SUPER MEGA WIN", "#ffe69a"),
    (35, "MEGA WIN", "#f6a7ff"),
    (20, "BIG WIN", "#ffbd77"),
    (5, "MINI WIN", "#8ef5ce"),
]
PAYLINES = [
    [1, 1, 1, 1, 1], [0, 0, 0, 0, 0], [2, 2, 2, 2, 2],
    [0, 1, 2, 1, 0], [2, 1, 0, 1, 2], [0, 0, 1, 2, 2],
    [2, 2, 1, 0, 0], [1, 0, 0, 0, 1], [1, 2, 2, 2, 1],
    [0, 1, 0, 1, 0],
]
SYMBOLS = [
    {"id": "star", "name": "STARDUST", "glyph": "✦", "color": "#ffd46a", "weight": 20, "pay": {3: 6, 4: 24, 5: 90}},
    {"id": "moon", "name": "MOON", "glyph": "☾", "color": "#b9c9ff", "weight": 23, "pay": {3: 4.5, 4: 18, 5: 75}},
    {"id": "planet", "name": "PLANET", "glyph": "◉", "color": "#f18d9b", "weight": 25, "pay": {3: 3.6, 4: 15, 5: 60}},
    {"id": "comet", "name": "COMET", "glyph": "☄", "color": "#82ddff", "weight": 27, "pay": {3: 3, 4: 12, 5: 45}},
    {"id": "crystal", "name": "CRYSTAL", "glyph": "◆", "color": "#d792ff", "weight": 30, "pay": {3: 2.4, 4: 9, 5: 36}},
    {"id": "wild", "name": "WILD", "glyph": "✹", "color": "#69f2c6", "weight": 8, "pay": {3: 9, 4: 30, 5: 240}},
    {"id": "scatter", "name": "SCATTER", "glyph": "✧", "color": "#fff0ae", "weight": 7, "pay": {}},
]
SYMBOL_BY_ID = {s["id"]: s for s in SYMBOLS}
SYMBOL_POOL = [s["id"] for s in SYMBOLS for _ in range(s["weight"])]


def money(value):
    text = f"{float(value):,.2f}".replace(",", " ").replace(".", ",")
    return text[:-3] if text.endswith(",00") else text


class SlotApp:
    """Astral Vault: five-reel, three-row, ten-line slot with scatter free spins."""

    def __init__(self, root, casino):
        self.root = root
        self.casino = casino
        self.bet_index = 0
        self.spinning = False
        self.auto_remaining = 0
        self.free_spins = 0
        self.bonus_active = False
        self.bonus_bet = None
        self.bonus_multiplier = FREE_SPIN_MULTIPLIER
        self.current_spin_bet = 0
        self.current_spin_free = False
        self.bonus_win = 0
        self.bonus_popup_active = False
        self.winning_cells = set()
        self.reel_geometry = None
        self.grid = self.random_grid()
        self.root.title("Astral Vault · Slot kasynowy")
        self.root.geometry("1180x720")
        self.root.minsize(980, 650)
        self.root.configure(bg="#0b0c1e")
        self.fullscreen = False
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)
        self.root.protocol("WM_DELETE_WINDOW", self.close_app)
        self.build_ui()
        self.loading_splash = show_loading_screen(self.root, "astral")

    @property
    def bankroll(self):
        return self.casino.bankroll

    @bankroll.setter
    def bankroll(self, value):
        self.casino.bankroll = round(max(0, float(value)), 2)

    @property
    def bet(self):
        return BET_STEPS[self.bet_index]

    def random_grid(self):
        return [[random.choice(SYMBOL_POOL) for _row in range(3)] for _col in range(5)]

    def build_ui(self):
        top = tk.Frame(self.root, bg="#0b0c1e")
        top.pack(fill="x", padx=25, pady=(15, 8))
        tk.Label(top, text="✦  ASTRAL VAULT", bg="#0b0c1e", fg=WHITE,
                 font=("Segoe UI", 21, "bold")).pack(side="left")
        tk.Label(top, text="COSMIC REELS · 5 × 3", bg="#0b0c1e", fg="#a8a6d9",
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=16, pady=(7, 0))
        self.wallet_label = tk.Label(top, text="", bg="#0b0c1e", fg=GOLD,
                                     font=("Segoe UI", 14, "bold"))
        self.wallet_label.pack(side="right", padx=(12, 0))
        self.fullscreen_button = tk.Button(top, text="⛶ PEŁNY EKRAN", command=self.toggle_fullscreen,
                                           bg="#242442", fg=WHITE, activebackground=GOLD,
                                           activeforeground=BG, relief="flat", font=("Segoe UI", 9, "bold"),
                                           padx=10, pady=7, cursor="hand2")
        self.fullscreen_button.pack(side="right", padx=8)
        tk.Button(top, text="‹ LOBBY", command=self.close_app, bg="#242442", fg=WHITE,
                  activebackground=GOLD, activeforeground=BG, relief="flat",
                  font=("Segoe UI", 9, "bold"), padx=10, pady=7, cursor="hand2").pack(side="right")

        self.stage = tk.Canvas(self.root, bg="#12132b", highlightthickness=1,
                               highlightbackground="#5b4a81", height=455)
        self.stage.pack(fill="both", expand=True, padx=25, pady=(0, 9))
        self.stage.bind("<Configure>", lambda _e: self.draw_stage())

        panel = tk.Frame(self.root, bg="#101126", highlightbackground="#3c3b64", highlightthickness=1)
        panel.pack(fill="x", padx=25, pady=(0, 14))
        row = tk.Frame(panel, bg="#101126")
        row.pack(fill="x", padx=17, pady=(11, 5))
        tk.Label(row, text="BET", bg="#101126", fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        self.bet_display = tk.Label(row, text="", bg="#191a37", fg=GOLD,
                                    font=("Segoe UI", 13, "bold"), padx=18, pady=6)
        self.bet_display.pack(side="left")
        tk.Button(row, text="‹", command=lambda: self.step_bet(-1), bg="#292a4d", fg=WHITE,
                  activebackground=GOLD, relief="flat", font=("Segoe UI", 13, "bold"),
                  width=3, cursor="hand2").pack(side="left", padx=(8, 3))
        tk.Button(row, text="›", command=lambda: self.step_bet(1), bg="#292a4d", fg=WHITE,
                  activebackground=GOLD, relief="flat", font=("Segoe UI", 13, "bold"),
                  width=3, cursor="hand2").pack(side="left")
        self.bet_range = tk.Label(row, text="0,10  ·  0,20  ·  0,50  ·  1  ·  2  ·  5  ·  10  ·  25  ·  50  ·  100 zł",
                                  bg="#101126", fg="#727292", font=("Segoe UI", 8))
        self.bet_range.pack(side="left", padx=13)
        self.bonus_label = tk.Label(row, text="", bg="#101126", fg="#7cf0c3",
                                    font=("Segoe UI", 10, "bold"))
        self.bonus_label.pack(side="right", padx=(8, 0))

        controls = tk.Frame(panel, bg="#101126")
        controls.pack(fill="x", padx=17, pady=(4, 12))
        self.spin_button = tk.Button(controls, text="✦  SPIN", command=self.spin,
                                     bg="#e8c66f", fg="#1b1730", activebackground="#ffe4a0",
                                     relief="flat", font=("Segoe UI", 12, "bold"), padx=23, pady=10,
                                     cursor="hand2")
        self.spin_button.pack(side="left")
        self.auto_button = tk.Button(controls, text="AUTO ×10", command=self.start_auto,
                                     bg="#27294a", fg=WHITE, activebackground=GOLD, relief="flat",
                                     font=("Segoe UI", 9, "bold"), padx=14, pady=11, cursor="hand2")
        self.auto_button.pack(side="left", padx=7)
        self.stop_button = tk.Button(controls, text="STOP", command=self.stop_auto,
                                     bg="#27294a", fg=WHITE, activebackground=GOLD, relief="flat",
                                     font=("Segoe UI", 9, "bold"), padx=12, pady=11, cursor="hand2")
        self.stop_button.pack(side="left", padx=(0, 7))
        self.buy_button = tk.Button(controls, text="BUY FREE SPINS", command=self.buy_bonus,
                                    bg="#663f82", fg=WHITE, activebackground="#9b66bd",
                                    relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=11,
                                    cursor="hand2")
        self.buy_button.pack(side="left", padx=7)
        self.paytable_button = tk.Button(controls, text="PAYTABLE  ⓘ", command=self.show_paytable,
                                         bg="#27294a", fg=WHITE, activebackground=GOLD,
                                         relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=11,
                                         cursor="hand2")
        self.paytable_button.pack(side="right")
        self.status = tk.Label(panel, text="10 payline · Wild zastępuje zwykłe symbole · Scatter uruchamia Free Spins",
                               bg="#101126", fg=MUTED, font=("Segoe UI", 9))
        self.status.pack(anchor="w", padx=18, pady=(0, 9))
        self.update_ui()

    def step_bet(self, amount):
        if self.spinning or self.bonus_active or self.bonus_popup_active: return
        self.bet_index = max(0, min(len(BET_STEPS)-1, self.bet_index+amount))
        self.update_ui()

    def update_ui(self):
        self.wallet_label.config(text=f"SALDO  {money(self.bankroll)} zł")
        shown_bet = self.bonus_bet if self.bonus_active else self.bet
        self.bet_display.config(text=f"{money(shown_bet)} zł" + ("  ·  ZAMROŻONA" if self.bonus_active else ""))
        if self.bonus_active:
            self.bonus_label.config(text=f"FREE SPINS  {self.free_spins}  ·  ×{self.bonus_multiplier}")
        else:
            self.bonus_label.config(text="")
        self.auto_button.config(state="disabled" if self.spinning or self.bonus_active or self.bonus_popup_active else "normal")
        self.stop_button.config(state="normal" if self.auto_remaining else "disabled")
        cost = round(self.bet*BONUS_BUY_MULTIPLIER, 2)
        self.spin_button.config(state="disabled" if self.spinning or self.bonus_active or self.bonus_popup_active else "normal",
                                text="KRĘCĘ…" if self.spinning else "✦  SPIN")
        self.buy_button.config(text=f"BUY BONUS  ·  {money(cost)} zł  ({BONUS_BUY_MULTIPLIER}× BET)",
                               state="disabled" if self.spinning or self.bonus_active or self.bonus_popup_active or self.bankroll < cost else "normal")
        for widget in self.root.winfo_children():
            if isinstance(widget, tk.Frame):
                for child in widget.winfo_children():
                    if isinstance(child, tk.Frame):
                        for item in child.winfo_children():
                            if isinstance(item, tk.Button) and item.cget("text") in ("‹", "›"):
                                item.config(state="disabled" if self.spinning or self.bonus_active or self.bonus_popup_active else "normal")
        self.draw_stage()

    def start_auto(self):
        if self.spinning or self.bonus_active or self.bonus_popup_active: return
        self.auto_remaining = 10
        self.status.config(text="AUTO ×10 · możesz zatrzymać przyciskiem STOP")
        self.spin()

    def stop_auto(self):
        self.auto_remaining = 0
        self.status.config(text="Automatyczne spiny zatrzymane.")
        self.update_ui()

    def buy_bonus(self):
        if self.spinning or self.bonus_active or self.bonus_popup_active: return
        cost = round(self.bet*BONUS_BUY_MULTIPLIER, 2)
        if self.bankroll < cost:
            self.status.config(text="Za mało środków na zakup bonusu.")
            return
        confirmed = messagebox.askyesno(
            "Astral Bonus",
            f"Kupić 8 darmowych spinów z mnożnikiem ×{FREE_SPIN_MULTIPLIER} za {money(cost)} zł?\nStawka w bonusie: {money(self.bet)} zł.",
            parent=self.root,
        )
        if not confirmed: return
        self.bankroll -= cost
        self.bonus_active = True
        self.bonus_bet = self.bet
        self.bonus_multiplier = FREE_SPIN_MULTIPLIER
        self.free_spins = 8
        self.bonus_win = 0
        self.casino.save_bankroll()
        self.status.config(text="ASTRAL BONUS · 8 darmowych spinów aktywowane!")
        play_effect("win")
        self.update_ui()
        self.root.after(850, self.spin)

    def spin(self):
        if self.spinning or self.bonus_popup_active: return
        if self.bonus_active:
            if self.free_spins <= 0: return
            self.free_spins -= 1
            self.current_spin_bet = self.bonus_bet
            self.current_spin_free = True
        else:
            if self.bankroll < self.bet:
                was_auto = self.auto_remaining > 0
                self.auto_remaining = 0
                self.status.config(text=("Auto zatrzymane · za mało środków na kolejny spin."
                                         if was_auto else "Za mało środków na spin przy tej stawce."))
                self.update_ui()
                return
            self.current_spin_bet = self.bet
            self.current_spin_free = False
            self.bankroll -= self.current_spin_bet
            self.casino.save_bankroll()
        self.spinning = True
        self.winning_cells = set()
        self.final_grid = self.random_grid()
        self.frame_number = 0
        play_effect("reels")
        self.update_ui()
        self.animate_reels()

    def animate_reels(self):
        frame = self.frame_number
        stopped = max(0, min(5, (frame-3)//2))
        display_grid = []
        for col in range(5):
            if col < stopped:
                display_grid.append(self.final_grid[col])
            else:
                display_grid.append([random.choice(SYMBOL_POOL) for _ in range(3)])
        self.draw_stage(display_grid)
        self.frame_number += 1
        if self.frame_number < 14:
            self.root.after(65+frame*2, self.animate_reels)
        else:
            self.grid = self.final_grid
            self.spinning = False
            self.settle_spin()

    def line_multiplier(self, symbol_id, count):
        return SYMBOL_BY_ID[symbol_id]["pay"].get(count, 0)

    def settle_spin(self):
        line_bet = self.current_spin_bet/len(PAYLINES)
        multiplier_bonus = self.bonus_multiplier if self.current_spin_free else 1
        total_win = 0
        completed_bonus = None
        winning_cells = set()
        winning_paths = []
        line_results = []
        for line in PAYLINES:
            sequence = [self.grid[col][line[col]] for col in range(5)]
            primary = next((symbol for symbol in sequence if symbol != "wild"), "wild")
            count = 0
            for symbol in sequence:
                if symbol == primary or symbol == "wild": count += 1
                else: break
            if primary == "scatter": count = 0
            if count >= 3:
                payout = round(line_bet*self.line_multiplier(primary, count)*multiplier_bonus, 2)
                total_win += payout
                path = [(col, line[col]) for col in range(count)]
                winning_cells.update(path)
                winning_paths.append(path)
                line_results.append((primary, count, payout))
        scatter_count = sum(symbol == "scatter" for column in self.grid for symbol in column)
        self.winning_cells = winning_cells
        if self.current_spin_free:
            self.bonus_win = round(self.bonus_win + total_win, 2)
        else:
            self.bankroll = round(self.bankroll + total_win, 2)
        if line_results:
            label = " · ".join(f"{SYMBOL_BY_ID[s]['name']} ×{n}: {money(p)} zł" for s, n, p in line_results)
            self.status.config(text=f"WYGRANA {money(total_win)} zł  ·  {label}")
            play_effect("win")
        else:
            self.status.config(text=f"Free spin {money(total_win)} zł" if self.current_spin_free else "Spin zakończony · spróbuj ponownie.")
        if not self.current_spin_free and scatter_count >= 3:
            awarded = 8 if scatter_count == 3 else 12 if scatter_count == 4 else 20
            self.bonus_active = True
            self.bonus_bet = self.current_spin_bet
            self.bonus_multiplier = FREE_SPIN_MULTIPLIER
            self.free_spins = awarded
            self.bonus_win = 0
            self.status.config(text=f"✦ ASTRAL BONUS! {scatter_count} SCATTER · {awarded} FREE SPINS · ×{self.bonus_multiplier}")
            play_effect("win")
        elif self.current_spin_free and scatter_count >= 3:
            added = min(5, 30-self.free_spins)
            if added > 0:
                self.free_spins += added
                self.status.config(text=f"RETRIGGER! +{added} FREE SPINS · ×{self.bonus_multiplier}")
        if self.current_spin_free and self.free_spins == 0:
            total_bonus = self.bonus_win
            completed_bonus = (total_bonus, self.bonus_bet)
            self.bankroll = round(self.bankroll + total_bonus, 2)
            self.bonus_active = False
            self.status.config(text=f"BONUS ZAKOŃCZONY · ŁĄCZNA WYGRANA {money(total_bonus)} zł")
            self.bonus_bet = None
        self.casino.save_bankroll()
        self.update_ui()
        if completed_bonus:
            if total_win > 0:
                self.show_bonus_spin_win(
                    total_win,
                    winning_paths,
                    on_done=lambda: self.show_bonus_win(
                        *completed_bonus,
                        on_done=self.advance_auto_if_needed,
                    ),
                )
            else:
                self.show_bonus_win(*completed_bonus, on_done=self.advance_auto_if_needed)
        elif self.current_spin_free and total_win > 0:
            self.show_bonus_spin_win(
                total_win,
                winning_paths,
                on_done=lambda: self.root.after(300, self.spin),
            )
        elif not self.current_spin_free:
            self.show_win(total_win)
        if self.bonus_active and self.free_spins > 0:
            if not (self.current_spin_free and total_win > 0):
                delay = 1550 if total_win > 0 else 720
                self.root.after(delay, self.spin)
        elif self.auto_remaining > 0:
            if completed_bonus is None:
                self.auto_remaining -= 1
                self.root.after(550, self.spin if self.auto_remaining else self.auto_complete)

    def advance_auto_if_needed(self):
        if self.auto_remaining > 0:
            self.advance_auto()

    def advance_auto(self):
        if self.auto_remaining <= 0:
            self.auto_complete()
            return
        self.auto_remaining -= 1
        self.root.after(550, self.spin if self.auto_remaining else self.auto_complete)

    def auto_complete(self):
        self.auto_remaining = 0
        self.status.config(text="Auto spin zakończony.")
        self.update_ui()

    def draw_stage(self, grid=None):
        if not hasattr(self, "stage") or not self.stage.winfo_exists(): return
        c = self.stage
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 100: return
        for i in range(18):
            y = h*i/18
            c.create_rectangle(0, y, w, y+h/18+1, fill="#11122b" if i % 2 else "#14142e", outline="")
        for i in range(64):
            x = (i*7919 % 997)/997*w
            y = (i*3571 % 991)/991*h
            radius = 1 if i % 5 else 2
            c.create_oval(x-radius, y-radius, x+radius, y+radius,
                          fill="#595783" if i % 3 else "#c2aedf", outline="")
        c.create_text(w/2, 30, text="THE ASTRAL VAULT", fill="#f2d891",
                      font=("Segoe UI", 15, "bold"), tags="ui")
        c.create_text(w/2, 51, text="FOLLOW THE CONSTELLATIONS · 10 LINES",
                      fill="#908fb8", font=("Segoe UI", 8, "bold"), tags="ui")
        if self.bonus_active:
            meter_w = min(520, w-40)
            c.create_rectangle(w/2-meter_w/2, 64, w/2+meter_w/2, 91,
                               fill="#211637", outline="#b079dd", width=2)
            c.create_text(w/2, 77,
                          text=f"BONUS WIN  {money(self.bonus_win)} zł   ·   FREE SPINS {self.free_spins}   ·   ×{self.bonus_multiplier}",
                          fill="#f2d891", font=("Segoe UI", 10, "bold"))
        source = grid or self.grid
        cell_w = min(112, (w-120)/5)
        gap_x, gap_y = 9, 8
        top_space = 100 if self.bonus_active else 68
        available_h = max(120, h-top_space-25)
        cell_h = min(112, (available_h-2*gap_y)/3)
        total_w = 5*cell_w+4*gap_x
        total_h = 3*cell_h+2*gap_y
        x0 = (w-total_w)/2
        y0 = top_space+(available_h-total_h)/2
        self.reel_geometry = (x0, y0, cell_w, cell_h, gap_x, gap_y)
        c.create_rectangle(x0-13, y0-13, x0+total_w+13, y0+total_h+13,
                           fill="#0a0b1c", outline="#76629a", width=2)
        for col in range(5):
            for row in range(3):
                x = x0+col*(cell_w+gap_x)
                y = y0+row*(cell_h+gap_y)
                symbol = SYMBOL_BY_ID[source[col][row]]
                active_win = (col, row) in self.winning_cells and not self.spinning
                fill = "#292447" if symbol["id"] == "scatter" else "#1c1d3a"
                c.create_rectangle(x+2, y+4, x+cell_w+2, y+cell_h+4,
                                   fill="#090a18", outline="")
                c.create_rectangle(x, y, x+cell_w, y+cell_h, fill=fill,
                                   outline="#78edc0" if active_win else "#4a456f", width=3 if active_win else 1,
                                   tags="reel-tile")
                c.create_oval(x+cell_w*.24, y+cell_h*.08, x+cell_w*.76, y+cell_h*.60,
                              fill="#222342", outline=symbol["color"], width=2, tags="symbol")
                c.create_text(x+cell_w/2, y+cell_h*.34, text=symbol["glyph"],
                              fill=symbol["color"], font=("Segoe UI Symbol", max(20, int(cell_h*.29)), "bold"),
                              tags="symbol")
                c.create_text(x+cell_w/2, y+cell_h*.78, text=symbol["name"],
                              fill="#dedaf5" if symbol["id"] != "scatter" else "#ffe39a",
                              font=("Segoe UI", 8, "bold"), tags="symbol")
    def show_win(self, amount):
        if amount <= 0: return
        c = self.stage
        c.delete("win-popup")
        w, h = c.winfo_width(), c.winfo_height()
        x, y = w/2, 84
        rect = c.create_rectangle(x-165, y-23, x+165, y+23, fill="#11162c", outline="#7af0c1",
                                  width=2, tags="win-popup")
        text = c.create_text(x, y, text=f"WIN  +{money(amount)} zł", fill="#a2f5ce",
                             font=("Segoe UI", 18, "bold"), tags="win-popup")
        def animate(frame=0):
            if frame >= 19 or not c.winfo_exists():
                c.delete("win-popup")
                return
            if frame < 5:
                c.itemconfigure(text, font=("Segoe UI", 18+frame, "bold"))
                c.move("win-popup", 0, -1)
            if frame > 12:
                c.itemconfigure(text, fill="#75bfa1" if frame < 16 else "#334b48")
            self.root.after(75, lambda: animate(frame+1))
        animate()

    def show_bonus_spin_win(self, amount, winning_paths, on_done=None):
        self.bonus_popup_active = True
        self.update_ui()
        c = self.stage
        width, height = c.winfo_width(), c.winfo_height()
        geometry = self.reel_geometry
        line_items = []
        if geometry:
            x0, y0, cell_w, cell_h, gap_x, gap_y = geometry
            colors = ["#78f4d0", "#ffe08a", "#a9b7ff", "#f39aff", "#7de3ff"]
            for index, path in enumerate(winning_paths):
                if len(path) < 2:
                    continue
                points = [
                    (x0 + col*(cell_w+gap_x) + cell_w/2,
                     y0 + row*(cell_h+gap_y) + cell_h/2)
                    for col, row in path
                ]
                start = points[0]
                color = colors[index % len(colors)]
                ids = []
                for stroke, stroke_width in (("#563f8a", 14), (color, 7), ("#fff8d8", 2)):
                    item = c.create_line(start[0], start[1], start[0], start[1],
                                         fill=stroke, width=stroke_width, smooth=True,
                                         capstyle="round", joinstyle="round", tags="bonus-spin-effect")
                    c.tag_lower(item, "symbol")
                    ids.append(item)
                line_items.append((points, ids))

        popup_y = height-31
        c.create_rectangle(width/2-156, popup_y-22, width/2+156, popup_y+20,
                           fill="#11162c", outline="#82f0cd", width=2,
                           tags="bonus-spin-effect")
        amount_id = c.create_text(width/2, popup_y-1, text="+0,00 zł",
                                  fill="#fff0b2", font=("Segoe UI", 21, "bold"),
                                  tags="bonus-spin-effect")

        def partial_points(points, progress):
            segments = len(points)-1
            travelled = min(float(segments), progress*segments)
            full_segments = int(travelled)
            coords = [points[0]]
            for index in range(full_segments):
                coords.append(points[index+1])
            if full_segments < segments:
                fraction = travelled-full_segments
                x1, y1 = points[full_segments]
                x2, y2 = points[full_segments+1]
                coords.append((x1+(x2-x1)*fraction, y1+(y2-y1)*fraction))
            if len(coords) == 1:
                coords.append(coords[0])
            return [value for point in coords for value in point]

        def finish():
            if not c.winfo_exists():
                return
            c.delete("bonus-spin-effect")
            self.winning_cells = set()
            self.bonus_popup_active = False
            self.update_ui()
            if on_done:
                on_done()

        def animate(frame=0):
            if not c.winfo_exists():
                return
            progress = min(1, frame/28)
            eased = 1-(1-progress)**2.4
            for points, ids in line_items:
                coords = partial_points(points, eased)
                for item in ids:
                    c.coords(item, *coords)
            c.itemconfigure(amount_id, text=f"+{money(round(amount*eased, 2))} zł",
                             font=("Segoe UI", 21+(2 if frame % 8 < 4 else 0), "bold"))
            if frame < 28:
                self.root.after(34, lambda: animate(frame+1))
            else:
                self.root.after(350, finish)

        animate()

    def show_bonus_win(self, amount, bet, on_done=None):
        self.bonus_popup_active = True
        self.update_ui()
        c = self.stage
        width, height = c.winfo_width(), c.winfo_height()
        cx, cy = width/2, height/2
        ratio = amount/bet if bet else 0
        ratio_text = f"{ratio:.1f}".replace(".", ",")
        tier, color = "BONUS COMPLETE", "#e6d9a8"
        for threshold, title, tier_color in BONUS_WIN_TIERS:
            if ratio >= threshold:
                tier, color = title, tier_color
                break

        c.delete("bonus-result")
        c.create_rectangle(cx-245, cy-108, cx+245, cy+108,
                           fill="#0c1024", outline="#e5c874", width=3, tags="bonus-result")
        c.create_rectangle(cx-237, cy-100, cx+237, cy+100,
                           fill="#151831", outline="#74659a", width=1, tags="bonus-result")
        c.create_text(cx, cy-70, text="ASTRAL BONUS COMPLETE", fill="#cbb4f6",
                      font=("Segoe UI", 10, "bold"), tags="bonus-result")
        title_id = c.create_text(cx, cy-32, text=tier, fill=color,
                                 font=("Segoe UI", 23, "bold"), tags="bonus-result")
        amount_id = c.create_text(cx, cy+18, text="+0,00 zł", fill="#fff0b2",
                                  font=("Segoe UI", 30, "bold"), tags="bonus-result")
        c.create_text(cx, cy+68, text=f"ŁĄCZNA WYGRANA BONUSU  ·  {ratio_text}× BET",
                      fill="#a7a5c9", font=("Segoe UI", 9, "bold"), tags="bonus-result")

        sparkles = []
        for index in range(18):
            side = -1 if index % 2 else 1
            x = cx + side*random.randint(178, 224)
            y = cy + random.randint(-92, 92)
            item = c.create_text(x, y, text="✦" if index % 2 else "·",
                                 fill="#bba2ed", font=("Segoe UI Symbol", random.randint(10, 17), "bold"),
                                 tags="bonus-result")
            sparkles.append(item)

        def animate(frame=0):
            if not c.winfo_exists():
                return
            progress = min(1, frame/32)
            eased = 1-(1-progress)**3
            shown = round(amount*eased, 2)
            c.itemconfigure(amount_id, text=f"+{money(shown)} zł",
                             font=("Segoe UI", 30+(2 if frame % 8 < 4 else 0), "bold"))
            if frame < 32:
                for index, item in enumerate(sparkles):
                    c.move(item, (-1 if index % 2 else 1)*0.45, -0.5)
                self.root.after(42, lambda: animate(frame+1))
            else:
                self.root.after(900, fade)

        def fade(frame=0):
            if not c.winfo_exists():
                return
            if frame >= 6:
                c.delete("bonus-result")
                self.bonus_popup_active = False
                self.update_ui()
                if on_done:
                    on_done()
                return
            c.itemconfigure(title_id, fill="#e6d9a8" if frame < 3 else "#726d61")
            c.itemconfigure(amount_id, fill="#fff0b2" if frame < 3 else "#726d61")
            self.root.after(95, lambda: fade(frame+1))

        animate()

    def show_paytable(self):
        text = (
            "ASTRAL VAULT · PAYTABLE\n\n"
            "Wynik liczy się na 10 liniach od lewej do prawej. Podany mnożnik dotyczy stawki jednej linii (1/10 BET).\n\n"
            "WILD: 3 = ×9 · 4 = ×30 · 5 = ×240\n"
            "STARDUST: 3 = ×6 · 4 = ×24 · 5 = ×90\n"
            "MOON: 3 = ×4,5 · 4 = ×18 · 5 = ×75\n"
            "PLANET: 3 = ×3,6 · 4 = ×15 · 5 = ×60\n"
            "COMET: 3 = ×3 · 4 = ×12 · 5 = ×45\n"
            "CRYSTAL: 3 = ×2,4 · 4 = ×9 · 5 = ×36\n\n"
            "3 SCATTERY: 8 free spins · 4: 12 · 5+: 20. Free spiny mają mnożnik ×2; 3+ scatter w bonusie dodaje 5 spinów (maks. 30).\n"
            f"Bonus Buy kosztuje {BONUS_BUY_MULTIPLIER}× wybranego BET i przyznaje 8 free spinów ×{FREE_SPIN_MULTIPLIER}.\n"
            "Wygrana bonusu trafia do salda po zakończeniu feature. Progi: MINI 5× · BIG 20× · MEGA 35× · SUPER MEGA 50× BET."
        )
        messagebox.showinfo("Astral Vault · Paytable", text, parent=self.root)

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
        self.auto_remaining = 0
        if self.bonus_active:
            self.bankroll = round(self.bankroll + self.bonus_win, 2)
            self.bonus_active = False
        self.casino.save_bankroll()
        self.root.destroy()
        self.casino.return_to_lobby()
