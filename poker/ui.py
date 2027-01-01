"""Tkinter lobby and table for Silesian Poker."""

from __future__ import annotations

import queue
import secrets
import socket
import threading
import tkinter as tk
from decimal import Decimal, InvalidOperation
from tkinter import messagebox, simpledialog

from blackjack import BG, FELT, GOLD, MUTED, RED, WHITE, format_amount
from loading_screen import show_loading_screen

from .network import PokerClient, PokerHostServer


PANEL = "#0d2b24"
EDGE = "#315346"
SOFT = "#a9c2b7"
HAND_NAMES_PL = {
    "High Card": "Wysoka karta", "One Pair": "Para", "Two Pair": "Dwie pary",
    "Three of a Kind": "Trójka", "Straight": "Strit", "Flush": "Kolor",
    "Full House": "Full", "Four of a Kind": "Kareta", "Straight Flush": "Poker",
    "Royal Flush": "Poker królewski", "Uncontested": "Bez showdownu",
}


def parse_money(text: str) -> int:
    try:
        value = Decimal(str(text).strip().replace(" ", "").replace(",", "."))
    except InvalidOperation as error:
        raise ValueError("Podaj prawidłową kwotę w złotych.") from error
    cents = value*100
    if cents != cents.to_integral_value():
        raise ValueError("Kwota może mieć najwyżej dwa miejsca po przecinku.")
    return int(cents)


def show_money(cents: int) -> str:
    sign = "−" if cents < 0 else ""
    cents = abs(int(cents))
    return f"{sign}{cents//100},{cents%100:02d} zł"


class PokerApp:
    def __init__(self, root: tk.Toplevel, casino):
        self.root, self.casino = root, casino
        self.client: PokerClient | None = None
        self.server: PokerHostServer | None = None
        self.state: dict | None = None
        self.player_id: str | None = None
        self.host_player_id: str | None = None
        self.buyin_debited = 0
        self.pending_rebuy = 0
        self.pending_rebuy_before = 0
        self.min_buyin = 0
        self.max_buyin = 0
        self.welcome_received = False
        self.connecting = False
        self.cashout_pending = False
        self.fullscreen = False
        self.net_ui_events: queue.Queue = queue.Queue()
        self.join_fields: dict[str, tk.StringVar] = {}
        root.title("Silesian Poker · Stół 21")
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        window_width = min(1160, max(700, screen_width-60))
        window_height = min(820, max(480, screen_height-100))
        self.window_width = window_width
        self.form_columns = 4 if window_width >= 1050 else 2
        root.geometry(f"{window_width}x{window_height}")
        root.minsize(min(760, window_width), min(500, window_height))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.leave_table)
        root.bind("<F11>", self.toggle_fullscreen)
        root.bind("<Escape>", self.exit_fullscreen)
        self.build_home()
        self.loading_splash = show_loading_screen(root, "poker", duration_ms=1250)
        root.after(100, self.poll_network)

    @property
    def bankroll(self):
        return self.casino.bankroll

    def _save_wallet(self):
        self.casino.save_bankroll()
        self.casino.refresh_wallet()
        if hasattr(self, "wallet_label") and self.wallet_label.winfo_exists():
            self.wallet_label.config(text=f"SALDO  {format_amount(self.bankroll)} zł")

    def toggle_fullscreen(self, _event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def exit_fullscreen(self, _event=None):
        self.fullscreen = False
        self.root.attributes("-fullscreen", False)

    def _header(self, title: str, subtitle: str = ""):
        if hasattr(self, "header") and self.header.winfo_exists():
            self.header.destroy()
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=26, pady=(20, 12))
        self.header = header
        tk.Button(header, text="‹ LOBBY", command=self.leave_table,
                  bg="#173a30", fg=WHITE, activebackground=GOLD,
                  relief="flat", font=("Segoe UI", 9, "bold"), padx=11, pady=7,
                  cursor="hand2").pack(side="left", padx=(0, 15))
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", anchor="w")
        tk.Label(title_box, text=title, bg=BG, fg=WHITE,
                 font=("Segoe UI", 16 if self.window_width < 900 else 19, "bold")).pack(anchor="w")
        if subtitle:
            tk.Label(title_box, text=subtitle, bg=BG, fg=MUTED,
                     font=("Segoe UI", 8 if self.window_width < 900 else 9),
                     wraplength=250 if self.window_width < 900 else 500).pack(anchor="w", pady=(2, 0))
        self.wallet_label = tk.Label(header, text=f"SALDO  {format_amount(self.bankroll)} zł",
                                     bg=BG, fg=GOLD, font=("Segoe UI", 10 if self.window_width < 900 else 13, "bold"))
        self.wallet_label.pack(side="right", padx=(8, 0))
        tk.Button(header, text="⛶", command=self.toggle_fullscreen, bg="#173a30", fg=WHITE,
                  activebackground=GOLD, relief="flat", font=("Segoe UI Symbol", 12, "bold"),
                  padx=9, pady=5, cursor="hand2").pack(side="right", padx=8)

    def _clear_body(self):
        if hasattr(self, "body_viewport") and self.body_viewport.winfo_exists():
            self.body_viewport.destroy()
        self.body_viewport = tk.Frame(self.root, bg=BG)
        self.body_viewport.pack(fill="both", expand=True, padx=(18, 12), pady=(0, 14))
        self.body_canvas = tk.Canvas(self.body_viewport, bg=BG, highlightthickness=0)
        self.body_scrollbar = tk.Scrollbar(self.body_viewport, orient="vertical",
                                           command=self.body_canvas.yview)
        self.body_canvas.configure(yscrollcommand=self.body_scrollbar.set)
        self.body_canvas.pack(side="left", fill="both", expand=True)
        self.body_scrollbar.pack(side="right", fill="y")
        self.body = tk.Frame(self.body_canvas, bg=BG)
        self.body_window = self.body_canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _event: self.body_canvas.configure(
            scrollregion=self.body_canvas.bbox("all")))
        self.body_canvas.bind("<Configure>", lambda event: self.body_canvas.itemconfigure(
            self.body_window, width=event.width))

    def build_home(self):
        self._header("♠  SILESIAN POKER", "Texas Hold’em · stół społecznościowy · wirtualne saldo")
        self._clear_body()
        self.home = tk.Frame(self.body, bg=BG)
        self.home.pack(fill="both", expand=True)
        panels = tk.Frame(self.home, bg=BG)
        panels.pack(fill="x", pady=(22, 14))
        self._home_card(panels, 0, "HOSTUJ STÓŁ", "Utwórz pokój i zaproś znajomych kodem lub adresem IP.",
                        "UTWÓRZ POKÓJ", self.show_host_form)
        self._home_card(panels, 1, "DOŁĄCZ DO GRY", "Połącz się w LAN albo ze zdalnym hostem z przekierowanym portem.",
                        "WPISZ ADRES STOŁU", self.show_join_form)
        saved = self.casino.load_game_state("poker", {}) or {}
        if saved.get("player_id") and saved.get("token") and saved.get("host"):
            resume = tk.Frame(self.home, bg="#10271f", highlightbackground=EDGE, highlightthickness=1)
            resume.pack(fill="x", pady=(4, 10))
            tk.Label(resume, text="Masz zapisane miejsce przy stole", bg="#10271f", fg=WHITE,
                     font=("Segoe UI", 11, "bold")).pack(side="left", padx=16, pady=13)
            tk.Button(resume, text="WZNÓW POŁĄCZENIE", command=self.resume_session,
                      bg=GOLD, fg=BG, relief="flat", font=("Segoe UI", 9, "bold"),
                      padx=12, pady=8).pack(side="right", padx=14, pady=8)
        rules = tk.Frame(self.home, bg="#0a211c", highlightbackground="#234438", highlightthickness=1)
        rules.pack(fill="both", expand=True, pady=(8, 0))
        tk.Label(rules, text="ZASADY STOŁU", bg="#0a211c", fg=GOLD,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=18, pady=(14, 6))
        text = ("No-limit Texas Hold’em dla 2–8 osób. Każdy dostaje dwie zakryte karty, a na stole pojawia się pięć kart wspólnych. "
                "Możesz pasować, czekać, sprawdzać, betować, przebijać albo wejść all-in. Silnik rozlicza układy siedmiokartowe, "
                "remisy, niepełne przebicia i pule boczne. Host rozdania zatwierdza w swoim kliencie; inni gracze widzą wyłącznie "
                "własne karty. Buy-in jest pobierany ze wspólnego lokalnego portfela, a żetony wracają przy opuszczeniu stołu.")
        tk.Label(rules, text=text, bg="#0a211c", fg=SOFT, justify="left", wraplength=990,
                 font=("Segoe UI", 10)).pack(anchor="w", padx=18, pady=(0, 15))
        tk.Label(self.home, text="Pokoje są hostowane przez gracza. Połączenie spoza LAN wymaga przekierowania portu TCP na routerze hosta.",
                 bg=BG, fg="#70877e", font=("Segoe UI", 9)).pack(anchor="w", pady=(12, 0))

    def _home_card(self, parent, column, title, description, button, command):
        card = tk.Frame(parent, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 8) if column == 0 else (8, 0))
        parent.grid_columnconfigure(column, weight=1)
        tk.Label(card, text="♠" if column == 0 else "⌖", bg=PANEL, fg=GOLD,
                 font=("Segoe UI Symbol", 34)).pack(anchor="w", padx=20, pady=(14, 0))
        tk.Label(card, text=title, bg=PANEL, fg=WHITE,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=20, pady=(1, 0))
        tk.Label(card, text=description, bg=PANEL, fg=MUTED,
                 wraplength=400, justify="left", font=("Segoe UI", 9)).pack(anchor="w", padx=20, pady=(5, 14))
        tk.Button(card, text=button, command=command, bg=GOLD, fg=BG,
                  activebackground="#f0d48b", relief="flat", font=("Segoe UI", 9, "bold"),
                  padx=14, pady=9, cursor="hand2").pack(anchor="w", padx=20, pady=(0, 17))

    def _form_panel(self, title: str, note: str):
        self._clear_body()
        tk.Label(self.body, text=title, bg=BG, fg=WHITE,
                 font=("Segoe UI", 17, "bold")).pack(anchor="w", pady=(10, 4))
        tk.Label(self.body, text=note, bg=BG, fg=MUTED,
                 font=("Segoe UI", 9), wraplength=1000, justify="left").pack(anchor="w", pady=(0, 14))
        self.form = tk.Frame(self.body, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        self.form.pack(fill="x", anchor="n")
        self.form_status = tk.Label(self.body, text="", bg=BG, fg=GOLD,
                                    font=("Segoe UI", 10, "bold"))
        self.form_status.pack(anchor="w", pady=12)

    def _field(self, parent, label, value, row, column=0, width=24):
        box = tk.Frame(parent, bg=PANEL)
        box.grid(row=row, column=column, sticky="w", padx=16, pady=10)
        tk.Label(box, text=label.upper(), bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        var = tk.StringVar(value=str(value))
        entry = tk.Entry(box, textvariable=var, width=width, bg="#071c18", fg=WHITE,
                         insertbackground=GOLD, relief="flat", font=("Segoe UI", 10))
        entry.pack(ipady=6)
        return var

    def show_host_form(self):
        self._form_panel("Utwórz stół", "Ustaw stawki i buy-in. Port 8765 jest domyślny; udostępnij go znajomym tylko zaufanym kanałem.")
        fields = [
            ("host_name", "Nazwa pokoju", "Silesian Poker"),
            ("host_buyin", "Buy-in (zł)", "100,00"),
            ("host_small", "Small blind (zł)", "0,50"),
            ("host_big", "Big blind (zł)", "1,00"),
            ("host_port", "Port TCP", "8765"),
            ("host_max", "Miejsca (2–8)", "8"),
            ("host_min_bb", "Min buy-in (BB)", "20"),
            ("host_max_bb", "Max buy-in (BB)", "200"),
            ("host_timer", "Limit ruchu (sek.)", "30"),
            ("host_player_name", "Nick hosta", "Gospodarz"),
        ]
        columns = self.form_columns
        for index, (attribute, label, value) in enumerate(fields):
            setattr(self, attribute, self._field(self.form, label, value,
                                                  index//columns, index%columns))
        for column in range(columns):
            self.form.grid_columnconfigure(column, weight=1)
        checkbox_row = (len(fields)+columns-1)//columns
        self.private_var = tk.BooleanVar(value=True)
        tk.Checkbutton(self.form, text="Pokój prywatny z kodem", variable=self.private_var,
                       bg=PANEL, fg=WHITE, selectcolor="#071c18", activebackground=PANEL,
                       activeforeground=WHITE, font=("Segoe UI", 9)).grid(row=checkbox_row, column=0,
                                                                          columnspan=columns, sticky="w", padx=16, pady=8)
        button_row = checkbox_row+1
        tk.Button(self.form, text="URUCHOM POKÓJ", command=self.start_host,
                  bg=GOLD, fg=BG, relief="flat", font=("Segoe UI", 10, "bold"), padx=16, pady=10).grid(
                      row=button_row, column=0, sticky="w", padx=16, pady=(4, 16))
        tk.Button(self.form, text="WRÓĆ", command=self.build_home, bg="#173a30", fg=WHITE,
                  relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=10).grid(
                      row=button_row, column=1 if columns > 1 else 0, sticky="w", padx=8, pady=(4, 16))

    def show_join_form(self):
        self._form_panel("Dołącz do stołu", "Wpisz adres IP lub nazwę hosta, port pokoju i kod prywatny, jeśli host go ustawił.")
        fields = [
            ("join_host", "Adres hosta", "127.0.0.1"),
            ("join_port", "Port TCP", "8765"),
            ("join_code", "Kod pokoju", ""),
            ("join_name", "Nazwa gracza", "Gracz"),
            ("join_buyin", "Buy-in (zł)", "100,00"),
        ]
        columns = self.form_columns
        for index, (attribute, label, value) in enumerate(fields):
            setattr(self, attribute, self._field(self.form, label, value,
                                                  index//columns, index%columns))
        for column in range(columns):
            self.form.grid_columnconfigure(column, weight=1)
        button_row = (len(fields)+columns-1)//columns
        tk.Button(self.form, text="DOŁĄCZ", command=self.join_room,
                  bg=GOLD, fg=BG, relief="flat", font=("Segoe UI", 10, "bold"), padx=18, pady=10).grid(
                      row=button_row, column=0, sticky="w", padx=16, pady=(4, 16))
        tk.Button(self.form, text="WRÓĆ", command=self.build_home, bg="#173a30", fg=WHITE,
                  relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=10).grid(
                      row=button_row, column=1 if columns > 1 else 0, sticky="w", padx=8, pady=(4, 16))

    def _validate_buyin(self, value: str) -> int:
        amount = parse_money(value)
        if amount <= 0 or amount > round(self.bankroll*100):
            raise ValueError("Buy-in musi być dodatni i nie może przekraczać salda.")
        return amount

    def start_host(self):
        try:
            buyin = self._validate_buyin(self.host_buyin.get())
            small, big = parse_money(self.host_small.get()), parse_money(self.host_big.get())
            port, max_players = int(self.host_port.get()), int(self.host_max.get())
            min_bb, max_bb = int(self.host_min_bb.get()), int(self.host_max_bb.get())
            turn_seconds = int(self.host_timer.get())
            if not 1 <= port <= 65535 or not 2 <= max_players <= 8:
                raise ValueError("Port musi być 1–65535, a liczba miejsc 2–8.")
            if small <= 0 or big < small or not 1 <= min_bb <= max_bb or not big*min_bb <= buyin <= big*max_bb:
                raise ValueError("Blindy lub zakres buy-inu są niespójne. Buy-in hosta musi mieścić się w zakresie BB.")
            if turn_seconds not in (15, 30, 45, 60):
                raise ValueError("Limit ruchu musi wynosić 15, 30, 45 albo 60 sekund.")
            code = "SC-"+"".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6)) if self.private_var.get() else ""
            self.server = PokerHostServer(port=port, room_code=code, small_blind=small,
                                          big_blind=big, max_players=max_players,
                                          min_buyin=big*min_bb, max_buyin=big*max_bb,
                                          turn_seconds=turn_seconds, room_name=self.host_name.get())
            self.server.start()
        except (ValueError, OSError) as error:
            messagebox.showerror("Nie udało się utworzyć pokoju", str(error), parent=self.root)
            return
        self.room_code_for_client = code
        self._begin_connect("127.0.0.1", self.server.port, self.host_player_name.get(), buyin, code,
                            new_buyin=buyin, host_mode=True)

    def join_room(self):
        try:
            buyin = self._validate_buyin(self.join_buyin.get())
            port = int(self.join_port.get())
            if not 1 <= port <= 65535:
                raise ValueError("Port musi być w zakresie 1–65535.")
            host = self.join_host.get().strip()
            if not host:
                raise ValueError("Podaj adres hosta.")
        except ValueError as error:
            messagebox.showerror("Nieprawidłowe dane", str(error), parent=self.root)
            return
        self._begin_connect(host, port, self.join_name.get(), buyin, self.join_code.get(), new_buyin=buyin)

    def resume_session(self):
        saved = self.casino.load_game_state("poker", {}) or {}
        self._begin_connect(saved.get("host", ""), int(saved.get("port", 0)),
                            saved.get("name", "Gracz"), 0, saved.get("room_code", ""),
                            player_id=saved.get("player_id", ""), token=saved.get("token", ""),
                            new_buyin=0)

    def _begin_connect(self, host, port, name, buyin, code, *, new_buyin=0,
                       player_id="", token="", host_mode=False):
        if new_buyin and new_buyin > round(self.bankroll*100):
            messagebox.showerror("Za małe saldo", "Nie masz środków na ten buy-in.", parent=self.root)
            if self.server:
                self.server.stop()
                self.server = None
            return
        if new_buyin:
            self.casino.bankroll = round(self.bankroll-new_buyin/100, 2)
            self.buyin_debited = new_buyin/100
            self._save_wallet()
        self.connecting = True
        self._form_status("Łączenie ze stołem…")

        def connect():
            try:
                client = PokerClient(host, port, name=name, buy_in=buyin, room_code=code,
                                     player_id=player_id, token=token)
                self.net_ui_events.put(("client", client, host, port, name, code, new_buyin))
            except (OSError, ValueError, TimeoutError) as error:
                self.net_ui_events.put(("connect_error", str(error), new_buyin))

        threading.Thread(target=connect, daemon=True).start()

    def _form_status(self, text):
        if hasattr(self, "form_status") and self.form_status.winfo_exists():
            self.form_status.config(text=text)

    def poll_network(self):
        if not self.root.winfo_exists():
            return
        while True:
            try:
                event = self.net_ui_events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "client":
                self.connecting = False
                _, self.client, self.session_host, self.session_port, self.session_name, self.session_code, _ = event
                self.welcome_received = False
            elif event[0] == "connect_error":
                _, error, refunded = event
                self.connecting = False
                if refunded:
                    self.casino.bankroll = round(self.bankroll+refunded/100, 2)
                    self.buyin_debited = 0
                    self._save_wallet()
                if self.server:
                    self.server.stop()
                    self.server = None
                self._form_status(f"Połączenie nieudane: {error}")
            elif event[0] == "server_ready":
                self.show_table()
        client = self.client
        if client:
            while True:
                try:
                    message = client.events.get_nowait()
                except queue.Empty:
                    break
                self._handle_server_message(message)
                if self.client is not client:
                    break
        self.root.after(70, self.poll_network)

    def _handle_server_message(self, message):
        kind = message.get("type")
        if kind == "welcome":
            self.welcome_received = True
            self.player_id = message.get("player_id")
            self.host_player_id = message.get("host_player_id")
            self.min_buyin = int(message.get("min_buyin", 0))
            self.max_buyin = int(message.get("max_buyin", 0))
            self.room_name = message.get("room_name", "Silesian Poker")
            previous = self.casino.load_game_state("poker", {}) or {}
            self.casino.save_game_state("poker", {
                "host": self.session_host, "port": self.session_port,
                "room_code": self.session_code, "name": self.session_name,
                "player_id": self.player_id, "token": message.get("token", ""),
                "cashouts": list(previous.get("cashouts", [])),
            })
            self.show_table()
        elif kind == "state":
            self.host_player_id = message.get("host_player_id", self.host_player_id)
            self.state = message.get("state", {})
            if self.pending_rebuy:
                player_state = next((p for p in self.state.get("players", []) if p["player_id"] == self.player_id), None)
                if player_state and player_state.get("stack", 0) >= self.pending_rebuy_before+self.pending_rebuy:
                    self.pending_rebuy = 0
            if not hasattr(self, "table_body") or not self.table_body.winfo_exists():
                self.show_table()
            else:
                self.render_state()
        elif kind == "cashout":
            self.cashout_pending = False
            transaction_id = str(message.get("transaction_id", ""))
            saved = self.casino.load_game_state("poker", {}) or {}
            completed = list(saved.get("cashouts", []))
            if not transaction_id or transaction_id not in completed:
                self.casino.bankroll = round(self.bankroll+int(message.get("stack", 0))/100, 2)
                if transaction_id:
                    completed.append(transaction_id)
            self.buyin_debited = 0
            self.casino.save_game_state("poker", {"cashouts": completed[-50:]})
            if self.server:
                self.server.stop()
                self.server = None
            self.client.close()
            self.client = None
            self.player_id = None
            self.state = None
            self.root.destroy()
            self.casino.return_to_lobby()
        elif kind == "error":
            if self.pending_rebuy:
                self.casino.bankroll = round(self.bankroll+self.pending_rebuy/100, 2)
                self.pending_rebuy = 0
                self.pending_rebuy_before = 0
                self._save_wallet()
                if hasattr(self, "table_status") and self.table_status.winfo_exists():
                    self.table_status.config(text=message.get("message", "Rebuy odrzucony; środki zwrócono."), fg="#e78b85")
            elif self.buyin_debited and not self.welcome_received:
                self.casino.bankroll = round(self.bankroll+self.buyin_debited, 2)
                self.buyin_debited = 0
                self._save_wallet()
                if self.server:
                    self.server.stop()
                    self.server = None
                self._form_status(message.get("message", "Połączenie odrzucone"))
                if self.client:
                    self.client.close()
                    self.client = None
            elif hasattr(self, "table_status") and self.table_status.winfo_exists():
                self.table_status.config(text=message.get("message", "Ruch odrzucony"), fg="#e78b85")
        elif kind == "disconnected":
            if self.cashout_pending:
                return
            if self.client and self.welcome_received:
                if hasattr(self, "table_status") and self.table_status.winfo_exists():
                    self.table_status.config(text="Połączenie przerwane. Możesz wznowić je z lobby.", fg="#e78b85")
                    if not hasattr(self, "reconnect_button") or not self.reconnect_button.winfo_exists():
                        self.reconnect_button = tk.Button(self.table_body, text="POŁĄCZ PONOWNIE",
                                                          command=self.reconnect_session,
                                                          bg=GOLD, fg=BG, relief="flat",
                                                          font=("Segoe UI", 9, "bold"), padx=12, pady=8)
                        self.reconnect_button.pack(anchor="w", pady=(0, 8))

    def show_table(self):
        if not hasattr(self, "table_body") or not self.table_body.winfo_exists():
            self._clear_body()
            self.table_body = tk.Frame(self.body, bg=BG)
            self.table_body.pack(fill="both", expand=True)
            self.table_status = tk.Label(self.table_body, text="Ładowanie stołu…", bg=BG, fg=GOLD,
                                         font=("Segoe UI", 10, "bold"),
                                         wraplength=max(400, self.window_width-90), justify="left")
            self.table_status.pack(anchor="w", pady=(0, 9))
            self.table_content = tk.Frame(self.table_body, bg=BG)
            self.table_content.pack(fill="both", expand=True)
        self.render_state()

    def render_state(self):
        if not hasattr(self, "table_content") or not self.table_content.winfo_exists() or not self.state:
            return
        for child in self.table_content.winfo_children():
            child.destroy()
        state = self.state
        me = next((p for p in state.get("players", []) if p["player_id"] == self.player_id), None)
        if not me:
            self.table_status.config(text="Miejsce gracza nie jest dostępne.", fg="#e78b85")
            return
        is_host = self.player_id == self.host_player_id
        current = state.get("current_player_id")
        if state.get("stage") in ("waiting", "complete"):
            text = "Stół oczekuje na graczy" if state.get("stage") == "waiting" else f"Rozdanie {state.get('hand')} zakończone"
        else:
            actor = next((p.get("name") for p in state.get("players", []) if p["player_id"] == current), "—")
            text = f"{state.get('stage', '').upper()}  ·  Ruch: {actor or 'automatyczne rozdanie'}"
        self.table_status.config(text=f"{getattr(self, 'room_name', 'Silesian Poker')}  ·  {text}    ·    blindy {show_money(state.get('small_blind', 0))} / {show_money(state.get('big_blind', 0))}", fg=GOLD)
        if self.player_id == self.host_player_id and self.server:
            code_text = self.server.room_code or "publiczny"
            try:
                host_address = socket.gethostbyname(socket.gethostname())
            except OSError:
                host_address = "adres hosta"
            invitation = f"{self.server.room_name}  ·  {host_address}:{self.server.port}  ·  kod {code_text}"
            self.table_status.config(text=self.table_status.cget("text") + f"    ·    {invitation}")

        summary = tk.Frame(self.table_content, bg="#0a211c", highlightbackground=EDGE, highlightthickness=1)
        summary.pack(fill="x", pady=(0, 11))
        tk.Label(summary, text=f"PULA  {show_money(state.get('pot', 0))}", bg="#0a211c", fg=GOLD,
                 font=("Segoe UI", 17, "bold")).pack(side="left", padx=18, pady=12)
        tk.Label(summary, text=f"ROZDANIE  {state.get('hand', 0)}", bg="#0a211c", fg=SOFT,
                 font=("Segoe UI", 10, "bold")).pack(side="right", padx=18)
        board_box = tk.Frame(self.table_content, bg=FELT, highlightbackground="#58826d", highlightthickness=1)
        board_box.pack(fill="x", pady=(0, 10))
        tk.Label(board_box, text="KARTY WSPÓLNE", bg=FELT, fg="#d2dbc8",
                 font=("Segoe UI", 8, "bold")).pack(pady=(8, 1))
        board_line = tk.Frame(board_box, bg=FELT)
        board_line.pack(pady=(2, 9))
        cards = state.get("board", [])
        for index in range(5):
            self._card_widget(board_line, cards[index] if index < len(cards) else "—", compact=True)

        seats = tk.Frame(self.table_content, bg=BG)
        seats.pack(fill="x", pady=(1, 8))
        players = state.get("players", [])
        for index, player in enumerate(players):
            active_turn = player["player_id"] == current
            border = GOLD if active_turn else EDGE
            seat = tk.Frame(seats, bg=PANEL, highlightbackground=border, highlightthickness=2 if active_turn else 1)
            seat.grid(row=index//4, column=index%4, sticky="nsew", padx=4, pady=4)
            seats.grid_columnconfigure(index%4, weight=1)
            name_text = player["name"] + ("  ●" if player.get("connected") else "  ○")
            tk.Label(seat, text=name_text, bg=PANEL, fg=GOLD if active_turn else WHITE,
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=9, pady=(7, 2))
            tk.Label(seat, text=f"Żetony {show_money(player.get('stack', 0))}  ·  stawka {show_money(player.get('street_bet', 0))}" +
                     ("  ·  ALL-IN" if player.get("all_in") else "  ·  PAS" if player.get("folded") else ""),
                     bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", padx=9)
            hole = player.get("cards")
            cards_row = tk.Frame(seat, bg=PANEL)
            cards_row.pack(anchor="w", padx=7, pady=(4, 7))
            for value in (hole if hole else (["▧", "▧"] if not player.get("folded") and state.get("stage") != "complete" else ["—", "—"])):
                self._card_widget(cards_row, value, tiny=True)

        result = state.get("last_result")
        if result:
            descriptions = []
            for pid, payout in result.get("payouts", {}).items():
                name = next((p["name"] for p in players if p["player_id"] == pid), "Gracz")
                raw_hand = result.get("hands", {}).get(pid, {}).get("rank", "Uncontested")
                hand_name = HAND_NAMES_PL.get(raw_hand, raw_hand)
                descriptions.append(f"{name}: +{show_money(payout)} · {hand_name}")
            tk.Label(self.table_content, text="   |   ".join(descriptions), bg=BG, fg=GOLD,
                     font=("Segoe UI", 10, "bold"), wraplength=1000).pack(anchor="w", pady=(2, 5))
            pot_lines = []
            for index, pot in enumerate(result.get("pots", [])):
                winners = ", ".join(next((p["name"] for p in players if p["player_id"] == pid), "Gracz")
                                    for pid in pot.get("winners", []))
                label = "Pula główna" if index == 0 else f"Side pot {index}"
                pot_lines.append(f"{label} {show_money(pot.get('amount', 0))}: {winners}")
            if pot_lines:
                tk.Label(self.table_content, text="  ·  ".join(pot_lines), bg=BG, fg=SOFT,
                         font=("Segoe UI", 8), wraplength=1000).pack(anchor="w", pady=(0, 3))
        history = state.get("history", [])[:5]
        if history:
            history_text = "  ·  ".join(
                f"#{item.get('hand', '?')}: " + ", ".join(
                    f"{next((p['name'] for p in players if p['player_id'] == pid), 'Gracz')} +{show_money(value)}"
                    for pid, value in item.get("payouts", {}).items())
                for item in history)
            tk.Label(self.table_content, text="OSTATNIE ROZDANIA  " + history_text,
                     bg=BG, fg=MUTED, font=("Segoe UI", 8), wraplength=1000,
                     justify="left").pack(anchor="w", pady=(2, 3))

        actions = tk.Frame(self.table_content, bg="#0a211c", highlightbackground=EDGE, highlightthickness=1)
        actions.pack(fill="x", side="bottom", pady=(6, 0))
        action_line = tk.Frame(actions, bg="#0a211c")
        action_line.pack(fill="x")
        wager_line = tk.Frame(actions, bg="#0a211c")
        wager_line.pack(fill="x")
        action_footer = tk.Frame(actions, bg="#0a211c")
        action_footer.pack(fill="x")
        legal = state.get("legal_actions", {})
        if current == self.player_id and legal.get("can_act"):
            self._action_button(action_line, "PAS", lambda: self.send_action("fold"), RED)
            if legal.get("can_check"):
                self._action_button(action_line, "CHECK", lambda: self.send_action("check"), "#315346")
            if legal.get("can_call"):
                self._action_button(action_line, f"CALL {show_money(legal.get('to_call', 0))}",
                                    lambda: self.send_action("call"), "#315346")
            self.raise_amount = tk.StringVar(value=show_money(legal.get("min_raise_to", state.get("big_blind", 100))).replace(" zł", ""))
            entry_box = tk.Frame(wager_line, bg="#0a211c")
            entry_box.pack(side="left", padx=(12, 3), pady=11)
            tk.Label(entry_box, text="KWOTA ŁĄCZNA (ZŁ)", bg="#0a211c", fg=MUTED,
                     font=("Segoe UI", 7, "bold")).pack(anchor="w")
            tk.Entry(entry_box, textvariable=self.raise_amount, width=10, bg="#071c18", fg=WHITE,
                     insertbackground=GOLD, relief="flat", font=("Segoe UI", 10)).pack(ipady=5)
            self._action_button(wager_line, "BET / RAISE", self.bet_or_raise, "#8c713a")
            self._action_button(wager_line, "ALL-IN", lambda: self.send_action("all_in"), "#8c3d42")
        elif state.get("stage") in ("waiting", "complete") and is_host and len(players) >= 2:
            self._action_button(action_line, "ROZDAJ KARTY", self.start_hand, GOLD)
        elif state.get("stage") in ("waiting", "complete"):
            tk.Label(action_line, text="Gospodarz rozpocznie rozdanie, gdy wszyscy będą gotowi.",
                     bg="#0a211c", fg=SOFT, font=("Segoe UI", 9)).pack(side="left", padx=14, pady=15)
        if state.get("stage") in ("waiting", "complete") and me.get("stack", 0) < self.max_buyin:
            tk.Button(action_line, text="REBUY", command=self.rebuy,
                      bg="#234438", fg=WHITE, relief="flat", font=("Segoe UI", 8, "bold"),
                      padx=9, pady=9).pack(side="left", padx=5, pady=9)
        if is_host:
            tk.Button(action_footer, text="KOPIUJ ZAPROSZENIE", command=self.copy_invitation,
                      bg="#234438", fg=WHITE, relief="flat", font=("Segoe UI", 8, "bold"),
                      padx=9, pady=9).pack(side="right", padx=5, pady=9)
        tk.Button(action_footer, text="ODDAJ ŻETONY I WYJDŹ", command=self.leave_table,
                  bg="#173a30", fg=WHITE, relief="flat", font=("Segoe UI", 8, "bold"),
                  padx=10, pady=9).pack(side="right", padx=12, pady=9)

    def _card_widget(self, parent, text, *, compact=False, tiny=False):
        width, height = (42, 58) if compact else (30, 42) if tiny else (38, 54)
        box = tk.Frame(parent, bg="#f5f0e2", width=width, height=height,
                       highlightbackground="#d6c99f", highlightthickness=1)
        box.pack(side="left", padx=2)
        box.pack_propagate(False)
        value = str(text)
        red = any(suit in value for suit in ("♥", "♦"))
        color = "#b63843" if red else "#17231f"
        tk.Label(box, text=value, bg="#f5f0e2", fg=color,
                 font=("Segoe UI", 11 if not tiny else 8, "bold")).place(relx=.5, rely=.5, anchor="center")

    def _action_button(self, parent, title, command, color):
        tk.Button(parent, text=title, command=command, bg=color, fg=WHITE,
                  activebackground=GOLD, activeforeground=BG, relief="flat",
                  font=("Segoe UI", 8, "bold"), padx=10, pady=10, cursor="hand2").pack(
                      side="left", padx=5, pady=8)

    def start_hand(self):
        self._send("start")

    def reconnect_session(self):
        saved = self.casino.load_game_state("poker", {}) or {}
        old_client = self.client
        if old_client:
            old_client.close()
        self.client = None
        if hasattr(self, "reconnect_button") and self.reconnect_button.winfo_exists():
            self.reconnect_button.destroy()
        self.welcome_received = False
        self._begin_connect(saved.get("host", ""), int(saved.get("port", 0)),
                            saved.get("name", "Gracz"), 0, saved.get("room_code", ""),
                            player_id=saved.get("player_id", ""), token=saved.get("token", ""),
                            new_buyin=0)

    def rebuy(self):
        player = next((p for p in self.state.get("players", []) if p["player_id"] == self.player_id), {})
        room = max(0, self.max_buyin-int(player.get("stack", 0)))
        if room <= 0:
            return
        entered = simpledialog.askstring("Rebuy", f"Dodaj żetony. Dostępne do maksimum: {show_money(room)}.",
                                         initialvalue=show_money(min(room, max(self.min_buyin, 10000))).replace(" zł", ""),
                                         parent=self.root)
        if entered is None:
            return
        try:
            amount = parse_money(entered)
            if amount < self.min_buyin or amount > room or amount > round(self.bankroll*100):
                raise ValueError(f"Rebuy musi wynosić co najmniej {show_money(self.min_buyin)} i mieścić się w limicie oraz saldzie.")
        except ValueError as error:
            messagebox.showerror("Nieprawidłowy rebuy", str(error), parent=self.root)
            return
        self.casino.bankroll = round(self.bankroll-amount/100, 2)
        self.pending_rebuy_before = int(player.get("stack", 0))
        self.pending_rebuy = amount
        self._save_wallet()
        self._send("rebuy", amount=amount)

    def copy_invitation(self):
        if not self.server:
            return
        try:
            host_address = socket.gethostbyname(socket.gethostname())
        except OSError:
            host_address = ""
        code = self.server.room_code or "(pokój publiczny)"
        invite = f"Silesian Poker: {host_address}:{self.server.port}\nKod pokoju: {code}\nPoza LAN wpisz publiczny adres hosta; router musi przekierować ten port TCP."
        self.root.clipboard_clear()
        self.root.clipboard_append(invite)
        if hasattr(self, "table_status") and self.table_status.winfo_exists():
            self.table_status.config(text="Zaproszenie skopiowano. Dla połączeń spoza LAN przekaż port TCP i podaj publiczny adres hosta.", fg=GOLD)

    def send_action(self, action):
        self._send("act", action=action)

    def bet_or_raise(self):
        try:
            amount = parse_money(self.raise_amount.get())
            if amount <= int(self.state.get("current_bet", 0)):
                raise ValueError
        except (ValueError, TypeError):
            messagebox.showerror("Nieprawidłowa stawka", "Podaj całkowitą kwotę betu/przebicia w tej rundzie.", parent=self.root)
            return
        action = "bet" if int(self.state.get("current_bet", 0)) == 0 else "raise"
        self._send("act", action=action, amount=amount)

    def _send(self, kind, **fields):
        if not self.client:
            return
        try:
            self.client.send(kind, **fields)
        except OSError as error:
            if hasattr(self, "table_status") and self.table_status.winfo_exists():
                self.table_status.config(text=f"Błąd połączenia: {error}", fg="#e78b85")

    def leave_table(self):
        if self.connecting:
            messagebox.showinfo("Łączenie", "Poczekaj, aż połączenie z pokojem się zakończy.", parent=self.root)
            return
        if not self.client:
            if self.server:
                self.server.stop()
                self.server = None
            self.root.destroy()
            self.casino.return_to_lobby()
            return
        if self.state and self.state.get("stage") not in ("waiting", "complete"):
            messagebox.showinfo("Rozdanie trwa", "Możesz odebrać swoje żetony po zakończeniu bieżącego rozdania.", parent=self.root)
            return
        if not self.cashout_pending:
            self.cashout_pending = True
            try:
                self.client.send("leave")
                if hasattr(self, "table_status") and self.table_status.winfo_exists():
                    self.table_status.config(text="Zamykam miejsce i zwracam żetony do wspólnego portfela…", fg=GOLD)
            except OSError as error:
                self.cashout_pending = False
                messagebox.showerror("Nie udało się opuścić stołu", str(error), parent=self.root)


