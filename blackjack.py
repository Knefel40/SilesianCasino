import random
import json
import tkinter as tk
from pathlib import Path
from audio_effects import play_effect
from loading_screen import show_loading_screen


BG = "#071c18"
FELT = "#0c4938"
GOLD = "#e4bd70"
MUTED = "#a9c2b7"
WHITE = "#fffdf7"
RED = "#bd3f45"
SUITS = [("♠", "#17231f"), ("♥", "#c23b45"), ("♦", "#c23b45"), ("♣", "#17231f")]
CHIPS = [(10, "#e9e9df"), (25, "#60b97c"), (50, "#5c8fe0"), (100, "#d75b63"), (500, "#b087d9")]


def format_amount(value):
    amount = round(float(value), 2)
    if amount.is_integer():
        return f"{int(amount):,}".replace(",", " ")
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",")


class Hand:
    def __init__(self, cards=None, wager=0, spot_index=0):
        self.cards = cards or []
        self.wager = wager
        self.spot_index = spot_index
        self.done = False
        self.from_split = False
        self.split_aces = False

    def value(self):
        total, aces = 0, 0
        for rank, _ in self.cards:
            if rank == "A":
                total += 11
                aces += 1
            elif rank in ("J", "Q", "K"):
                total += 10
            else:
                total += int(rank)
        while total > 21 and aces:
            total -= 10
            aces -= 1
        return total

    def soft(self):
        total, aces = 0, 0
        for rank, _ in self.cards:
            if rank == "A": total += 11; aces += 1
            elif rank in ("J", "Q", "K"): total += 10
            else: total += int(rank)
        return aces > 0 and total <= 21

    def blackjack(self):
        return len(self.cards) == 2 and self.value() == 21 and not self.from_split


class BlackjackApp:
    def __init__(self, root, casino=None):
        self.casino = casino
        self.root = root
        self.root.title("Blackjack · Stół 21")
        self.root.geometry("1120x790")
        self.root.minsize(900, 680)
        self.root.configure(bg=BG)
        self.is_fullscreen = False
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)
        self.initial_bankroll = 5000
        self.bankroll = self.load_bankroll()
        self.bet = 0
        self.spot_bets = [0] * 5
        self.bet_chips = []
        self.last_bet_chips = []
        self.selected_chip = 25
        self.drag_amount = None
        self.animating = False
        self.dealer_hidden = False
        self.shoe = []
        self.hands = []
        self.hand_idx = 0
        self.dealer = Hand()
        self.phase = "betting"
        self.message = "Wybierz żetony i postaw zakład, aby rozpocząć."
        self.rounds = 0
        self.wins = self.losses = self.pushes = 0
        self.build_ui()
        self.new_shoe()
        self.draw()
        self.show_splash()
        self.root.protocol("WM_DELETE_WINDOW", self.close_app)

    def build_ui(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=26, pady=(18, 12))
        tk.Label(top, text="♠  BLACKJACK", bg=BG, fg=WHITE, font=("Segoe UI", 23, "bold")).pack(side="left")
        tk.Label(top, text="STÓŁ 21   ·   TRYB SOLO", bg=BG, fg=GOLD, font=("Segoe UI", 10, "bold")).pack(side="left", padx=18, pady=(8, 0))
        self.bank_label = tk.Label(top, text="", bg=BG, fg=GOLD, font=("Segoe UI", 15, "bold"))
        self.bank_label.pack(side="right", pady=(6, 0))
        if self.casino:
            tk.Button(top, text="‹  LOBBY", command=self.close_app, bg="#173a30", fg=WHITE,
                      activebackground=GOLD, activeforeground=BG, relief="flat",
                      font=("Segoe UI", 9, "bold"), padx=12, pady=8, cursor="hand2").pack(side="right", padx=(0, 10))
        self.fullscreen_button = tk.Button(top, text="⛶  PEŁNY EKRAN", command=self.toggle_fullscreen,
                                           bg="#173a30", fg=WHITE, activebackground=GOLD,
                                           activeforeground=BG, relief="flat", font=("Segoe UI", 9, "bold"),
                                           padx=12, pady=8, cursor="hand2")
        self.fullscreen_button.pack(side="right", padx=(0, 18), pady=(4, 0))

        self.table = tk.Canvas(self.root, bg=FELT, highlightthickness=1, highlightbackground="#356b55")
        self.table.pack(fill="both", expand=True, padx=26)
        self.table.bind("<Configure>", lambda _e: self.draw())
        self.table.bind("<Button-3>", self.undo_field_chip)

        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=26, pady=(12, 4))
        self.chip_frame = tk.Frame(bottom, bg=BG)
        self.chip_frame.pack(side="left")
        tk.Label(self.chip_frame, text="LEWY KLIK: POŁÓŻ  ·  PRAWY KLIK: COFNIJ Z POLA", bg=BG, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 2))
        self.chip_canvas = tk.Canvas(self.chip_frame, width=410, height=52, bg=BG, highlightthickness=0)
        self.chip_canvas.pack(anchor="w")
        self.chip_canvas.bind("<ButtonPress-1>", self.begin_chip_drag)
        self.chip_canvas.bind("<ButtonRelease-1>", self.end_chip_drag)
        self.root.bind_all("<B1-Motion>", self.move_chip_drag)
        self.root.bind_all("<ButtonRelease-1>", self.end_chip_drag)
        self.action_frame = tk.Frame(bottom, bg=BG)
        self.action_frame.pack(side="right")
        self.buttons = {}
        for key, label in [("deal", "ROZDAJ"), ("hit", "DOBIERZ"), ("stand", "PAS"), ("double", "PODWÓJ"), ("split", "SPLIT"), ("clear", "WYCZYŚĆ"), ("new", "NOWA RUNDA"), ("rebet_play", "POSTAW PONOWNIE I GRAJ"), ("rebet_edit", "POSTAW PONOWNIE"), ("replay", "NOWA GRA · 5000 ZŁ")]:
            b = tk.Button(self.action_frame, text=label, command=lambda k=key: self.action(k),
                          bg="#d8b66d" if key in ("deal", "new") else "#173a30", fg="#10251e" if key in ("deal", "new") else WHITE,
                          activebackground=GOLD, activeforeground=BG, disabledforeground="#647a70", relief="flat",
                          font=("Segoe UI", 9, "bold"), padx=11, pady=10, cursor="hand2")
            self.buttons[key] = b
        stats = tk.Frame(self.root, bg=BG)
        stats.pack(fill="x", padx=28, pady=(4, 13))
        self.status = tk.Label(stats, text="", bg=BG, fg=MUTED, font=("Segoe UI", 10))
        self.status.pack(side="left")
        tk.Label(stats, text="BJ 3:2    ·    KRUPIER STOI NA SOFT 17    ·    6 TALII", bg=BG, fg="#658176", font=("Segoe UI", 8, "bold")).pack(side="right")

    def new_shoe(self):
        ranks = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
        self.shoe = [(r, s) for _ in range(6) for r in ranks for s, _c in SUITS]
        random.shuffle(self.shoe)

    def toggle_fullscreen(self, _event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes("-fullscreen", self.is_fullscreen)
        self.fullscreen_button.configure(
            text="⛶  WYJDŹ Z PEŁNEGO EKRANU" if self.is_fullscreen else "⛶  PEŁNY EKRAN"
        )
        return "break"

    def exit_fullscreen(self, _event=None):
        if self.is_fullscreen:
            self.is_fullscreen = False
            self.root.attributes("-fullscreen", False)
            self.fullscreen_button.configure(text="⛶  PEŁNY EKRAN")
            return "break"

    def card(self):
        if len(self.shoe) < 52: self.new_shoe()
        return self.shoe.pop()

    @staticmethod
    def save_path():
        if __import__("sys").platform == "win32":
            base = Path.home() / "AppData" / "Roaming" / "BlackjackStol21"
        else:
            base = Path.home() / ".config" / "blackjack-stol-21"
        return base / "save.json"

    def load_bankroll(self):
        if self.casino:
            return self.casino.bankroll
        try:
            data = json.loads(self.save_path().read_text(encoding="utf-8"))
            return max(0, round(float(data.get("bankroll", self.initial_bankroll)), 2))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return self.initial_bankroll

    def save_bankroll(self, amount=None):
        if amount is None:
            balance = self.bankroll
            if self.phase == "betting": balance += self.bet
            elif self.phase in ("playing", "animating"): balance += sum(hand.wager for hand in self.hands)
        else:
            balance = amount
        if self.casino:
            self.casino.bankroll = max(0, round(float(balance), 2))
            self.casino.save_bankroll()
            return
        path = self.save_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"bankroll": max(0, round(float(balance), 2))}), encoding="utf-8")
        temp.replace(path)

    def close_app(self):
        try:
            self.save_bankroll()
        finally:
            self.root.destroy()
            if self.casino:
                self.casino.return_to_lobby()

    def show_splash(self):
        self.loading_splash = show_loading_screen(self.root, "blackjack")

    def begin_chip_drag(self, event):
        if self.phase != "betting" or self.animating: return
        index = max(0, min(len(CHIPS)-1, int(event.x // 80)))
        self.drag_amount = CHIPS[index][0]
        self.selected_chip = self.drag_amount
        self.draw_chips()
        self.update_drag_ghost(event.x_root, event.y_root)

    def move_chip_drag(self, event):
        if self.drag_amount is not None:
            self.update_drag_ghost(event.x_root, event.y_root)

    def update_drag_ghost(self, root_x, root_y):
        self.table.delete("drag-ghost")
        tx, ty = root_x - self.table.winfo_rootx(), root_y - self.table.winfo_rooty()
        if 0 <= tx <= self.table.winfo_width() and 0 <= ty <= self.table.winfo_height():
            color = dict(CHIPS).get(self.drag_amount, GOLD)
            self.table.create_oval(tx-21, ty-21, tx+21, ty+21, fill=color, outline=WHITE,
                                   width=2, tags="drag-ghost")
            self.table.create_text(tx, ty, text=str(self.drag_amount), fill="#15221d",
                                   font=("Segoe UI", 8, "bold"), tags="drag-ghost")

    def end_chip_drag(self, event):
        if self.drag_amount is None: return
        amount = self.drag_amount
        tx, ty = event.x_root - self.table.winfo_rootx(), event.y_root - self.table.winfo_rooty()
        w, h = self.table.winfo_width(), self.table.winfo_height()
        cy = h * .53
        spot = min(range(5), key=lambda i: abs(tx - w*(.1 + .2*i))) if w else 0
        cx = w*(.1 + .2*spot)
        dropped = 0 <= tx <= w and 0 <= ty <= h and (tx-cx)**2 + (ty-cy)**2 <= 48**2
        self.drag_amount = None
        self.table.delete("drag-ghost")
        if dropped and self.bankroll >= amount:
            self.bankroll -= amount
            self.bet += amount
            self.spot_bets[spot] += amount
            self.bet_chips.append((spot, amount))
            play_effect("chip")
            self.message = f"Pole {spot+1}: {self.spot_bets[spot]} zł. Zakłady razem: {self.bet} zł."
            self.save_bankroll()
        elif dropped:
            self.message = "Za mało środków na ten żeton."
        self.draw()

    def undo_field_chip(self, event):
        if self.phase != "betting" or self.animating:
            return
        width, height = self.table.winfo_width(), self.table.winfo_height()
        cy = height * .53
        spot = min(range(5), key=lambda i: abs(event.x - width*(.1 + .2*i)))
        cx = width*(.1 + .2*spot)
        if (event.x-cx)**2 + (event.y-cy)**2 > 48**2:
            return
        for i in range(len(self.bet_chips)-1, -1, -1):
            chip_spot, amount = self.bet_chips[i]
            if chip_spot == spot:
                del self.bet_chips[i]
                self.bet -= amount
                self.spot_bets[spot] -= amount
                self.bankroll += amount
                play_effect("chip")
                self.message = f"Cofnięto żeton {amount} zł z pola {spot+1}."
                self.save_bankroll()
                self.draw()
                return
        self.message = f"Na polu {spot+1} nie ma już żetonów do cofnięcia."
        self.draw()

    def action(self, key):
        if key == "clear" and self.phase == "betting":
            self.bankroll += self.bet; self.bet = 0; self.spot_bets = [0]*5; self.bet_chips.clear(); self.message = "Zakłady wyczyszczone."; self.save_bankroll(); self.draw(); return
        if key == "deal" and self.phase == "betting": self.start_round(); return
        if key == "new" and self.phase == "finished":
            self.phase = "betting"; self.bet = 0; self.spot_bets = [0]*5; self.bet_chips.clear()
            self.hands = []; self.dealer = Hand(); self.dealer_hidden = False
            self.message = "Przeciągnij żetony na pole zakładu."; self.draw(); return
        if key == "replay" and self.phase == "finished":
            self.bankroll = self.initial_bankroll; self.bet = 0; self.spot_bets = [0]*5; self.bet_chips.clear()
            self.hands = []; self.dealer = Hand(); self.dealer_hidden = False
            self.rounds = self.wins = self.losses = self.pushes = 0
            self.phase = "betting"; self.message = "Nowa gra. Przeciągnij żetony na pole zakładu."
            self.save_bankroll()
            self.draw(); return
        if key == "rebet_edit" and self.phase == "finished":
            self.place_previous_bets(play=False); return
        if key == "rebet_play" and self.phase == "finished":
            self.place_previous_bets(play=True); return
        if self.phase != "playing" or self.animating: return
        hand = self.hands[self.hand_idx]
        if key == "hit":
            self.animating = True
            card = self.card()
            self.animate_card(card, "player", self.hand_idx, lambda: self.after_hit())
        elif key == "stand":
            hand.done = True; self.advance_hand()
        elif key == "double" and len(hand.cards) == 2 and self.bankroll >= hand.wager:
            self.bankroll -= hand.wager; hand.wager *= 2; self.save_bankroll(); self.animating = True
            self.animate_card(self.card(), "player", self.hand_idx, lambda: self.after_double())
        elif key == "split" and sum(h.spot_index == hand.spot_index for h in self.hands) < 4 and len(hand.cards) == 2 and hand.cards[0][0] == hand.cards[1][0] and not hand.split_aces and self.bankroll >= hand.wager:
            self.bankroll -= hand.wager
            self.save_bankroll()
            c1, c2 = hand.cards
            h1, h2 = Hand([c1], hand.wager, hand.spot_index), Hand([c2], hand.wager, hand.spot_index)
            h1.from_split = h2.from_split = True
            self.hands[self.hand_idx:self.hand_idx + 1] = [h1, h2]
            self.save_bankroll()
            self.animating = True
            self.animate_card(self.card(), "player", self.hand_idx,
                              lambda: self.animate_card(self.card(), "player", self.hand_idx + 1,
                                                        self.after_split, expected_count=2), expected_count=2)
        self.draw()

    def place_previous_bets(self, play):
        if not self.last_bet_chips:
            self.message = "Nie ma jeszcze poprzednich zakładów do powtórzenia."
            self.draw()
            return
        total = sum(amount for _spot, amount in self.last_bet_chips)
        if total > self.bankroll:
            self.message = f"Poprzednie zakłady wynosiły {total} zł, a dostępne saldo to {self.bankroll} zł."
            self.draw()
            return
        self.bankroll -= total
        self.bet = total
        self.spot_bets = [0] * 5
        self.bet_chips = list(self.last_bet_chips)
        for spot, amount in self.bet_chips:
            self.spot_bets[spot] += amount
        self.hands = []
        self.dealer = Hand()
        self.dealer_hidden = False
        self.phase = "betting"
        self.message = "Poprzednie zakłady ustawione. Możesz je zmienić albo rozdać."
        self.save_bankroll()
        self.draw()
        if play:
            self.start_round()

    @staticmethod
    def rank_value(rank): return 10 if rank in ("J", "Q", "K") else 11 if rank == "A" else int(rank)

    def after_hit(self):
        self.animating = False
        if self.hands[self.hand_idx].value() >= 21: self.advance_hand()
        self.draw()

    def after_double(self):
        self.animating = False
        self.hands[self.hand_idx].done = True
        self.advance_hand()
        self.draw()

    def after_split(self):
        self.animating = False
        first, second = self.hands[self.hand_idx:self.hand_idx+2]
        if first.cards[0][0] == second.cards[0][0] == "A":
            first.done = second.done = True
            first.split_aces = second.split_aces = True
            self.finish_round()
        elif first.value() == 21:
            self.advance_hand()
        self.draw()

    def start_round(self):
        if self.bet < 1:
            self.message = "Najpierw postaw zakład."; self.draw(); return
        active_spots = [(i, wager) for i, wager in enumerate(self.spot_bets) if wager > 0]
        if not active_spots:
            self.message = "Postaw zakład na co najmniej jednym polu."; self.draw(); return
        self.last_bet_chips = list(self.bet_chips)
        self.bet = 0
        self.spot_bets = [0] * 5
        self.bet_chips.clear()
        self.hands = [Hand([], wager, spot) for spot, wager in active_spots]
        self.dealer = Hand()
        self.dealer_hidden = True
        self.hand_idx = 0; self.phase = "animating"; self.animating = True; self.rounds += 1
        self.initial_deal = [("player", i) for i in range(len(self.hands))]
        self.initial_deal.append(("dealer", 0))
        self.initial_deal += [("player", i) for i in range(len(self.hands))]
        self.initial_deal.append(("dealer", 0))
        self.save_bankroll()
        self.deal_initial_card(0)

    def deal_initial_card(self, index):
        if index >= len(self.initial_deal):
            self.animating = False
            self.phase = "playing"
            if self.dealer.blackjack():
                self.finish_round()
            else:
                for hand in self.hands:
                    if hand.blackjack(): hand.done = True
                self.hand_idx = next((i for i, hand in enumerate(self.hands) if not hand.done), 0)
                if all(hand.done for hand in self.hands): self.finish_round()
            self.draw()
            return
        who, hand_index = self.initial_deal[index]
        card = self.card()
        self.animate_card(card, who, hand_index, lambda: self.deal_initial_card(index + 1), expected_count=2)

    def animate_card(self, card, who, hand_index, callback, expected_count=None):
        c = self.table
        width, height = c.winfo_width(), c.winfo_height()
        cx = width / 2
        if who == "dealer":
            cards = self.dealer.cards
            target_y = 43
        else:
            cards = self.hands[hand_index].cards
            cx, _ = self.hand_position(hand_index, width, height)
            target_y = height-180
        total = expected_count or len(cards) + 1
        index = len(cards)
        start_x, step, _ = self.card_layout(cx, total, 190 if who == "player" else 300)
        target_x = start_x + index*step
        target_y = height-155 if who == "player" else 43
        x, y = width-68, height*.48
        play_effect("card")
        self.draw_card(x, y, card, tags=("fly",))
        steps = 14

        def move(step=0):
            if step >= steps:
                c.delete("fly")
                (self.dealer if who == "dealer" else self.hands[hand_index]).cards.append(card)
                self.draw()
                callback()
                return
            dx, dy = (target_x-x)/steps, (target_y-y)/steps
            c.move("fly", dx, dy)
            self.root.after(16, lambda: move(step+1))
        move()

    def hand_position(self, hand_index, width=None, height=None):
        width = width or self.table.winfo_width()
        height = height or self.table.winfo_height()
        hand = self.hands[hand_index]
        spot_x = width * (.1 + .2 * hand.spot_index)
        same_spot = [i for i, other in enumerate(self.hands) if other.spot_index == hand.spot_index]
        local_index = same_spot.index(hand_index)
        offset = (local_index - (len(same_spot)-1)/2) * 34
        return spot_x + offset, height - 155

    def advance_hand(self):
        self.hands[self.hand_idx].done = True
        for i in range(self.hand_idx + 1, len(self.hands)):
            if not self.hands[i].done:
                self.hand_idx = i; return
        self.finish_round()

    def finish_round(self):
        if self.phase == "finished": return
        self.phase = "animating"
        self.animating = True
        self.dealer_hidden = False
        self.draw()

        def dealer_step():
            needs_card = any(h.value() <= 21 for h in self.hands) and self.dealer.value() < 17
            if needs_card:
                self.animate_card(self.card(), "dealer", 0, dealer_step)
            else:
                self.settle_round()
        dealer_step()

    def settle_round(self):
        self.animating = False
        self.phase = "finished"
        messages = []
        net_result = 0
        for i, hand in enumerate(self.hands, 1):
            pv, dv = hand.value(), self.dealer.value()
            if hand.blackjack() and not self.dealer.blackjack():
                payout = hand.wager * 2.5; self.wins += 1; outcome = "BLACKJACK · WYGRANA 3:2"
            elif pv > 21:
                payout = 0; self.losses += 1; outcome = "PRZEGRANA · BUST"
            elif self.dealer.blackjack() and not hand.blackjack():
                payout = 0; self.losses += 1; outcome = "PRZEGRANA · KRUPIER MA BJ"
            elif self.dealer.value() > 21 or pv > dv:
                payout = hand.wager * 2; self.wins += 1; outcome = "WYGRANA"
            elif pv == dv:
                payout = hand.wager; self.pushes += 1; outcome = "REMIS · ZWROT ZAKŁADU"
            else:
                payout = 0; self.losses += 1; outcome = "PRZEGRANA"
            self.bankroll += round(float(payout), 2)
            net_result += payout - hand.wager
            messages.append(f"Ręka {i}: {outcome}")
        self.message = "   ·   ".join(messages)
        if self.bankroll == 0: self.message += "   ·   Budżet wyczerpany."
        self.save_bankroll()
        self.draw()
        if net_result > 0:
            play_effect("win")
            self.show_win_banner(net_result)

    def draw_card(self, x, y, card, hidden=False, active=False, tags=("ui",)):
        w, h = 48, 66
        tag_options = {"tags": tags}
        if hidden:
            self.table.create_rectangle(x, y, x+w, y+h, fill="#17352e", outline=GOLD, width=2, **tag_options)
            self.table.create_rectangle(x+5, y+5, x+w-5, y+h-5, outline="#59806b", width=1, **tag_options)
            self.table.create_text(x+w/2, y+h/2, text="♠", fill=GOLD, font=("Segoe UI Symbol", 20), **tag_options)
            return
        rank, suit = card; color = next(c for s, c in SUITS if s == suit)
        self.table.create_rectangle(x+2, y+3, x+w+2, y+h+3, fill="#08251e", outline="", **tag_options)
        self.table.create_rectangle(x, y, x+w, y+h, fill=WHITE, outline=GOLD if active else "#dedbd0", width=2 if active else 1, **tag_options)
        self.table.create_text(x+7, y+7, text=rank, fill=color, font=("Segoe UI", 9, "bold"), anchor="nw", **tag_options)
        self.table.create_text(x+7, y+22, text=suit, fill=color, font=("Segoe UI Symbol", 8), anchor="nw", **tag_options)
        self.table.create_text(x+w/2, y+h/2, text=suit, fill=color, font=("Segoe UI Symbol", 20), **tag_options)

    @staticmethod
    def card_layout(cx, count, max_width):
        card_width, gap = 48, 6
        full_width = count*card_width + max(0, count-1)*gap
        total_width = min(max_width, full_width)
        step = card_width + gap if count <= 1 else (total_width-card_width)/(count-1)
        return cx-total_width/2, step, total_width

    def draw_cards(self, cards, cx, y, active=False, hide_second=False, max_width=190):
        start, step, _ = self.card_layout(cx, len(cards), max_width)
        for i, card in enumerate(cards): self.draw_card(start+i*step, y, card, hide_second and i == 1, active)

    def draw(self):
        if not hasattr(self, "table"): return
        c = self.table; c.delete("ui")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 100: return
        c.create_oval(w*.18, -h*.56, w*.82, h*.29, outline="#438066", width=2, tags="ui")
        if self.phase == "betting":
            for spot, amount in enumerate(self.spot_bets):
                bx, by = w*(.1+.2*spot), h*.53
                edge = GOLD if amount else "#89a99a"
                if amount:
                    c.create_oval(bx-48, by-48, bx+48, by+48, outline=edge, width=3, tags="ui")
                else:
                    c.create_oval(bx-48, by-48, bx+48, by+48, outline=edge, width=2,
                                  dash=(3, 3), tags="ui")
                c.create_text(bx, by-13, text=f"POLE {spot+1}", fill="#d5e5da",
                              font=("Segoe UI", 8, "bold"), tags="ui")
                c.create_text(bx, by+11, text=f"{amount} zł", fill=GOLD if amount else MUTED,
                              font=("Segoe UI", 13, "bold"), tags="ui")
                chips = [value for chip_spot, value in self.bet_chips if chip_spot == spot]
                for i, value in enumerate(chips[-4:]):
                    yy = by+33-i*4
                    c.create_oval(bx-12, yy-8, bx+12, yy+8, fill=dict(CHIPS).get(value, GOLD),
                                  outline=WHITE, width=1, tags="ui")
        c.create_text(w/2, 24, text="KRUPIER", fill=MUTED, font=("Segoe UI", 9, "bold"), tags="ui")
        if self.dealer.cards:
            hide = self.dealer_hidden
            if hide:
                start, step, _ = self.card_layout(w/2, 2, 300)
                self.draw_card(start, 43, self.dealer.cards[0])
                self.draw_card(start+step, 43, None, hidden=True)
                dv = self.dealer.cards[0][0]
                score = "A / ?" if dv == "A" else f"{self.rank_value(dv)} / ?"
            else:
                self.draw_cards(self.dealer.cards, w/2, 43, max_width=300)
                score = f"{self.dealer.value()}" + (" · BJ" if self.dealer.blackjack() else "")
            c.create_text(w/2, 151, text=score, fill=GOLD, font=("Segoe UI", 11, "bold"), tags="ui")
        if self.hands:
            visible_spots = sorted({hand.spot_index for hand in self.hands})
            for spot in visible_spots:
                spot_hands = [hand for hand in self.hands if hand.spot_index == spot]
                spot_x = w*(.1+.2*spot)
                spot_wager = sum(hand.wager for hand in spot_hands)
                c.create_text(spot_x, h-204, text=f"POLE {spot+1} · {spot_wager} zł",
                              fill=GOLD, font=("Segoe UI", 8, "bold"), tags="ui")
            for idx, hand in enumerate(self.hands):
                cx, card_y = self.hand_position(idx, w, h)
                active = self.phase == "playing" and idx == self.hand_idx
                spot_x = w*(.1+.2*hand.spot_index)
                if active:
                    c.create_oval(spot_x-96, card_y-18, spot_x+96, h-39,
                                  outline="#f1d27e", width=3, tags="ui")
                    c.create_text(spot_x, card_y-29, text="TWOJA TURA",
                                  fill="#ffdf83", font=("Segoe UI", 9, "bold"), tags="ui")
                local_number = sum(1 for hnd in self.hands[:idx+1] if hnd.spot_index == hand.spot_index)
                c.create_text(cx, card_y-13, text=f"RĘKA {local_number}",
                              fill=GOLD if active else MUTED, font=("Segoe UI", 8, "bold"), tags="ui")
                self.draw_cards(hand.cards, cx, card_y, active)
                score = f"{hand.value()}" + (" · BUST" if hand.value() > 21 else " · BJ" if hand.blackjack() else "")
                c.create_text(cx, h-72, text=score, fill=GOLD if active else WHITE,
                              font=("Segoe UI", 9, "bold"), tags="ui")
        else:
            c.create_text(w/2, h*.56, text="POSTAW ZAKŁAD", fill="#d5e5da", font=("Segoe UI", 13, "bold"), tags="ui")
        c.create_text(w/2, h-17, text=self.message, fill=WHITE, font=("Segoe UI", 10, "bold"), tags="ui")
        self.bank_label.config(text=f"BUDŻET  {format_amount(self.bankroll)}  zł")
        shown_bet = self.bet if self.phase == "betting" else sum(hand.wager for hand in self.hands)
        self.status.config(text=f"Rundy: {self.rounds}     Wygrane: {self.wins}     Remisy: {self.pushes}     Przegrane: {self.losses}     Zakłady: {shown_bet} zł")
        self.draw_chips()
        self.set_button("deal", self.phase == "betting" and self.bet > 0)
        self.set_button("clear", self.phase == "betting" and self.bet > 0)
        previous_total = sum(amount for _spot, amount in self.last_bet_chips)
        can_rebet = self.phase == "finished" and bool(self.last_bet_chips) and previous_total <= self.bankroll
        self.set_button("rebet_play", can_rebet)
        self.set_button("rebet_edit", can_rebet)
        self.set_button("new", self.phase == "finished" and self.bankroll > 0)
        self.set_button("replay", self.phase == "finished" and self.bankroll == 0)
        hand = self.hands[self.hand_idx] if self.phase == "playing" and not self.animating else None
        self.set_button("hit", bool(hand and hand.value() < 21))
        self.set_button("stand", bool(hand))
        self.set_button("double", bool(hand and len(hand.cards) == 2 and self.bankroll >= hand.wager))
        self.set_button("split", bool(hand and sum(h.spot_index == hand.spot_index for h in self.hands) < 4 and len(hand.cards) == 2 and hand.cards[0][0] == hand.cards[1][0] and not hand.split_aces and self.bankroll >= hand.wager))
        if self.phase == "finished" and self.bankroll == 0: self.buttons["new"].configure(state="disabled")

    def set_button(self, key, enabled):
        self.buttons[key].pack_forget()
        if self.phase == "betting":
            visible_keys = ("deal", "clear")
        elif self.phase == "playing":
            visible_keys = ("hit", "stand", "double", "split")
        elif self.phase == "finished" and self.bankroll == 0:
            visible_keys = ("rebet_play", "rebet_edit", "replay")
        elif self.phase == "finished":
            visible_keys = ("rebet_play", "rebet_edit", "new")
        else:
            visible_keys = ()
        visible = key in visible_keys
        if visible: self.buttons[key].pack(side="left", padx=(7, 0))
        self.buttons[key].configure(state="normal" if enabled else "disabled")

    def draw_chips(self):
        self.chip_canvas.delete("all")
        for i, (amount, color) in enumerate(CHIPS):
            x = 40 + i*80
            disabled = self.phase != "betting" or self.bankroll < amount
            fill = "#53645d" if disabled else color
            self.chip_canvas.create_oval(x-21, 4, x+21, 46, fill=fill,
                                         outline=GOLD if amount == self.selected_chip else WHITE,
                                         width=3 if amount == self.selected_chip else 1)
            self.chip_canvas.create_text(x, 25, text=str(amount), fill="#17231f",
                                         font=("Segoe UI", 8, "bold"))

    def show_win_banner(self, amount):
        c = self.table
        c.delete("win-banner")
        width, height = c.winfo_width(), c.winfo_height()
        x, y = width/2, height*.43
        label = f"WYGRANA  +{amount:g} zł"
        c.create_rectangle(x-190, y-32, x+190, y+32, fill="#09271f", outline=GOLD,
                           width=2, tags="win-banner")
        shadow = c.create_text(x+1, y+1, text=label, fill="#071c18",
                               font=("Segoe UI", 20, "bold"), tags="win-banner")
        title = c.create_text(x, y, text=label, fill="#f3d783",
                              font=("Segoe UI", 20, "bold"), tags="win-banner")

        def animate(frame=0):
            if frame >= 24 or not c.winfo_exists():
                c.delete("win-banner")
                return
            lift = min(frame, 10) * 1.4
            c.move("win-banner", 0, -lift if frame < 10 else 0)
            if frame < 8:
                size = 20 + frame
                c.itemconfigure(title, font=("Segoe UI", size, "bold"))
                c.itemconfigure(shadow, font=("Segoe UI", size, "bold"))
            if frame > 15:
                colors = ["#d9c477", "#b0a86f", "#858e69", "#5c735e", "#365444", "#09271f", "#09271f", "#09271f"]
                color = colors[min(frame - 16, len(colors)-1)]
                c.itemconfigure(title, fill=color)
            self.root.after(85, lambda: animate(frame + 1))
        animate()


if __name__ == "__main__":
    from casino import CasinoApp
    root = tk.Tk()
    CasinoApp(root)
    root.mainloop()
