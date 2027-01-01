"""Small host-authoritative room transport using only Python's standard library.

The host runs the table and validates every move. Players connect directly to
the host over TCP; rooms can be private (join code) or open (no code). A host
behind a router must forward the selected TCP port for friends outside the LAN.
"""

from __future__ import annotations

import json
import queue
import secrets
import socket
import threading
import time
import uuid

from .engine import PokerError, PokerTable


def _money_text(cents: int) -> str:
    cents = int(cents)
    return f"{cents//100},{cents%100:02d} zł"


def _send(sock: socket.socket, lock: threading.Lock, payload: dict) -> None:
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    with lock:
        sock.sendall(raw)


class PokerHostServer:
    """One authoritative Hold'em room, hosted by a player's desktop."""

    def __init__(self, *, port: int, room_code: str = "", small_blind: int = 5,
                 big_blind: int = 10, max_players: int = 8, min_buyin: int = 100,
                 max_buyin: int = 10000, turn_seconds: int = 30, room_name: str = "Silesian Poker"):
        self.port = int(port)
        self.room_code = room_code.strip().upper()
        self.room_name = room_name.strip()[:32] or "Silesian Poker"
        self.min_buyin, self.max_buyin = int(min_buyin), int(max_buyin)
        self.table = PokerTable(small_blind, big_blind, max_players=max_players,
                                turn_seconds=turn_seconds)
        self._lock = threading.RLock()
        self._clients: dict[str, tuple[socket.socket, threading.Lock]] = {}
        self._auth: dict[str, str] = {}
        self.host_player_id: str | None = None
        self._stopping = threading.Event()
        self._listener: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._turn_started_at = time.monotonic()

    def start(self) -> None:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("0.0.0.0", self.port))
        listener.listen(16)
        listener.settimeout(.5)
        self.port = listener.getsockname()[1]
        self._listener = listener
        self._thread = threading.Thread(target=self._accept_loop, name="poker-host", daemon=True)
        self._thread.start()
        threading.Thread(target=self._turn_timer, name="poker-turn-timer", daemon=True).start()

    def stop(self) -> None:
        self._stopping.set()
        if self._listener:
            try:
                self._listener.close()
            except OSError:
                pass
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
        for sock, _ in clients:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def _accept_loop(self) -> None:
        while not self._stopping.is_set():
            try:
                sock, _address = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            thread = threading.Thread(target=self._client_loop, args=(sock,), daemon=True)
            thread.start()

    def _turn_timer(self) -> None:
        while not self._stopping.wait(.5):
            with self._lock:
                if self.table.stage not in self.table.STREETS or not self.table.current_player_id:
                    self._turn_started_at = time.monotonic()
                    continue
                if time.monotonic()-self._turn_started_at < self.table.turn_seconds:
                    continue
                current = self.table.current_player_id
                try:
                    self.table.act(current, "fold")
                except PokerError:
                    continue
                self._turn_started_at = time.monotonic()
                self._broadcast_locked()

    def _client_loop(self, sock: socket.socket) -> None:
        sock.settimeout(None)
        send_lock = threading.Lock()
        player_id: str | None = None
        try:
            reader = sock.makefile("r", encoding="utf-8", newline="\n")
            first = reader.readline(16385)
            if not first or len(first) > 16384:
                raise PokerError("Niepoprawne zgłoszenie do pokoju")
            hello = json.loads(first)
            if hello.get("type") != "hello":
                raise PokerError("Najpierw podaj dane gracza")
            if self.room_code and str(hello.get("room_code", "")).upper() != self.room_code:
                raise PokerError("Kod pokoju jest nieprawidłowy")
            with self._lock:
                requested_id = str(hello.get("player_id", ""))
                token = str(hello.get("token", ""))
                if requested_id and self._auth.get(requested_id) == token:
                    player = self.table.players.get(requested_id)
                    if player is None or player.connected:
                        raise PokerError("Nie można wznowić tego miejsca")
                    player_id = requested_id
                    player.connected = True
                else:
                    buy_in = int(hello.get("buy_in", 0))
                    if not self.min_buyin <= buy_in <= self.max_buyin:
                        raise PokerError(f"Buy-in musi wynosić od {_money_text(self.min_buyin)} do {_money_text(self.max_buyin)}")
                    player_id = uuid.uuid4().hex
                    name = str(hello.get("name", "Gracz"))[:24]
                    self.table.add_player(player_id, name, buy_in, buy_in)
                    token = secrets.token_urlsafe(24)
                    self._auth[player_id] = token
                    if self.host_player_id is None:
                        self.host_player_id = player_id
                self._clients[player_id] = (sock, send_lock)
                welcome = {"type": "welcome", "player_id": player_id, "token": token,
                           "host_player_id": self.host_player_id,
                           "room_name": self.room_name,
                           "small_blind": self.table.small_blind,
                           "big_blind": self.table.big_blind,
                           "min_buyin": self.min_buyin, "max_buyin": self.max_buyin}
            _send(sock, send_lock, welcome)
            with self._lock:
                self._broadcast_locked()
            for line in reader:
                if len(line) > 16384:
                    raise PokerError("Wiadomość jest za długa")
                try:
                    message = json.loads(line)
                    self._handle(player_id, sock, send_lock, message)
                except (ValueError, TypeError, KeyError) as error:
                    _send(sock, send_lock, {"type": "error", "message": str(error)})
        except (OSError, UnicodeError, json.JSONDecodeError, PokerError, ValueError) as error:
            try:
                _send(sock, send_lock, {"type": "error", "message": str(error)})
            except OSError:
                pass
        finally:
            try:
                sock.close()
            except OSError:
                pass
            if player_id:
                with self._lock:
                    current = self._clients.get(player_id)
                    if current and current[0] is sock:
                        self._clients.pop(player_id, None)
                        player = self.table.players.get(player_id)
                        if player:
                            player.connected = False
                            self._handle_disconnect_locked(player_id)
                        self._broadcast_locked()

    def _handle_disconnect_locked(self, player_id: str) -> None:
        table = self.table
        player = table.players.get(player_id)
        if not player or table.stage not in table.STREETS or player.folded or player.all_in:
            return
        if table.current_player_id == player_id:
            table.act(player_id, "fold")
            return
        player.folded = True
        table.pending.discard(player_id)
        live = [candidate for candidate in table.players.values() if not candidate.folded]
        if len(live) == 1:
            table._award_uncontested(live[0])
        elif not table.pending:
            table._advance_round()

    def _handle(self, player_id: str, sock: socket.socket, send_lock: threading.Lock,
                message: dict) -> None:
        with self._lock:
            if self._clients.get(player_id, (None,))[0] is not sock:
                raise PokerError("To połączenie nie jest już aktywne")
            kind = message.get("type")
            if kind == "start":
                if player_id != self.host_player_id:
                    raise PokerError("Nowe rozdanie może uruchomić gospodarz")
                self.table.start_hand()
            elif kind == "act":
                self.table.act(player_id, str(message.get("action", "")), message.get("amount"))
            elif kind == "rebuy":
                amount = int(message.get("amount", 0))
                if amount < self.min_buyin:
                    raise PokerError(f"Minimalny rebuy wynosi {_money_text(self.min_buyin)}")
                self.table.rebuy(player_id, amount, self.max_buyin)
            elif kind == "leave":
                if self.table.stage not in ("waiting", "complete"):
                    raise PokerError("Możesz odejść po zakończeniu rozdania")
                if player_id == self.host_player_id and len(self.table.players) > 1:
                    raise PokerError("Gospodarz może zamknąć pokój dopiero, gdy pozostali gracze odbiorą żetony")
                stack = self.table.remove_player(player_id)
                self._clients.pop(player_id, None)
                self._auth.pop(player_id, None)
                _send(sock, send_lock, {"type": "cashout", "stack": stack,
                                        "transaction_id": f"{player_id}:{uuid.uuid4().hex}"})
                sock.shutdown(socket.SHUT_RDWR)
                sock.close()
                self._broadcast_locked()
                return
            else:
                raise PokerError("Nieznane polecenie")
            self._turn_started_at = time.monotonic()
            self._broadcast_locked()

    def _broadcast_locked(self) -> None:
        for player_id, (sock, send_lock) in list(self._clients.items()):
            try:
                _send(sock, send_lock, {"type": "state", "state": self.table.public_state(player_id),
                                        "host_player_id": self.host_player_id})
            except OSError:
                pass


class PokerClient:
    """Threaded client; messages are read from ``events`` on the Tk thread."""

    def __init__(self, host: str, port: int, *, name: str, buy_in: int = 0,
                 room_code: str = "", player_id: str = "", token: str = ""):
        self.events: queue.Queue[dict] = queue.Queue()
        self.sock = socket.create_connection((host.strip(), int(port)), timeout=5)
        self.sock.settimeout(None)
        self._send_lock = threading.Lock()
        self._closed = threading.Event()
        self.player_id = player_id
        self.token = token
        _send(self.sock, self._send_lock,
              {"type": "hello", "name": name, "buy_in": buy_in, "room_code": room_code,
               "player_id": player_id, "token": token})
        self._reader = threading.Thread(target=self._read_loop, name="poker-client", daemon=True)
        self._reader.start()

    def _read_loop(self) -> None:
        try:
            reader = self.sock.makefile("r", encoding="utf-8", newline="\n")
            for line in reader:
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if message.get("type") == "welcome":
                    self.player_id = message.get("player_id", "")
                    self.token = message.get("token", "")
                self.events.put(message)
        except (OSError, UnicodeError):
            pass
        finally:
            self._closed.set()
            self.events.put({"type": "disconnected"})

    def send(self, kind: str, **fields) -> None:
        if self._closed.is_set():
            raise OSError("Połączenie z pokojem zostało przerwane")
        _send(self.sock, self._send_lock, {"type": kind, **fields})

    def close(self) -> None:
        self._closed.set()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
