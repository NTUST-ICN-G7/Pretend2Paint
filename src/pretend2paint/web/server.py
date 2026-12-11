"""Pair one browser with one existing RuntimeThread over same-origin LAN HTTP."""

from __future__ import annotations

import ipaddress
import json
import queue
import secrets
import threading
import time
from collections import deque
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from typing import Any

from pretend2paint.common.app import AppCommand, CreateRoom, EnterRoom, LeaveRoom
from pretend2paint.core.flow import (
    CastVote,
    GuessWord,
    LobbySettings,
    NextRound,
    StartGame,
    SubmitDrawing,
    UiCommand,
    UpdateConfig,
    drawing_from_payload,
)
from pretend2paint.runtime import RuntimeOptions, RuntimeThread
from pretend2paint.ui.app_logic import AppState, room_code
from pretend2paint.ui.countdown import Countdown
from pretend2paint.ui.i18n import word

MAX_BODY = 512 * 1024
IDLE_SECONDS = 25
LAN_NETWORKS = tuple(
    ipaddress.IPv4Network(net)
    for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")
)
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


def lan_address(raw: str) -> str:
    """Validate a private or loopback IPv4 address."""
    ip = ipaddress.IPv4Address(raw)
    if not any(ip in network for network in LAN_NETWORKS):
        raise ValueError("請使用區網 IPv4 或 127.0.0.1")
    return str(ip)


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return {field.name: _plain(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, tuple | frozenset):
        return [_plain(item) for item in value]
    return value


def _limited(history: deque[float], now: float, count: int, seconds: float) -> bool:
    while history and history[0] <= now - seconds:
        history.popleft()
    if len(history) >= count:
        return True
    history.append(now)
    return False


def _text(value: Any, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("文字欄位格式或長度不正確")
    return value.strip()


class _Session:
    def __init__(self, options: RuntimeOptions, port: int) -> None:
        self.commands: queue.Queue[Any] = queue.Queue(maxsize=4)
        self.events: queue.Queue[Any] = queue.Queue()
        self.runtime = RuntimeThread(self.commands, self.events, options)
        self.state = AppState()
        self.clock = Countdown()
        self.revision = 0
        self.port = port
        self.seen = time.monotonic()
        self.polls: deque[float] = deque()
        self.actions: deque[float] = deque()
        self.runtime.start()

    def sync(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            state = self.state
            before = (state.room, state.view, state.rooms, state.error)
            state.apply(event)
            if before != (state.room, state.view, state.rooms, state.error):
                self.revision += 1
            room, view = self.state.room, self.state.view
            self.clock.sync(
                (room.room_id, view.attempt_id, view.phase) if room and view else None,
                view.seconds_left if view else None,
            )

    def snapshot(self) -> dict[str, Any]:
        room, view = self.state.room, self.state.view
        rooms = [
            {
                "id": entry.room_id,
                "name": entry.name,
                "code": room_code(entry.room_id),
                "open": entry.open,
                "players": entry.players,
            }
            for entry in self.state.rooms
            if entry.open
        ]
        return {
            "revision": self.revision,
            "me": room.my_id if room else None,
            "host": room.room_id if room else None,
            "code": room_code(room.room_id) if room else None,
            "room_port": self.port if room and room.is_owner else None,
            "rooms": rooms,
            "view": _plain(view) if view is not None else None,
            "words": _words(view),
            "seconds": self.clock.remaining(),
            "error": self.state.error,
        }

    def command(self, body: dict[str, Any]) -> AppCommand | UiCommand:
        if set(body) != {"action", "payload"} or not isinstance(body["payload"], dict):
            raise ValueError("操作格式錯誤")
        payload = body["payload"]
        match body["action"], set(payload):
            case "create", keys if keys == {"name", "nickname"}:
                return CreateRoom(_text(payload["name"], 32), _text(payload["nickname"], 16))
            case "join", keys if keys == {"room", "nickname"}:
                target = _text(payload["room"], 80)
                nickname = _text(payload["nickname"], 16)
                matches = [
                    entry
                    for entry in self.state.rooms
                    if entry.open and target in (entry.room_id, room_code(entry.room_id))
                ]
                if len(matches) == 1:
                    return EnterRoom(nickname, room_id=matches[0].room_id)
                host, colon, port = target.partition(":")
                lan_address(host)
                if colon and (
                    not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535
                ):
                    raise ValueError("UDP 埠格式錯誤")
                return EnterRoom(nickname, address=target)
            case "leave", keys if not keys:
                return LeaveRoom()
            case "start", keys if not keys:
                return StartGame()
            case "settings", keys if keys <= {"rounds", "phase_seconds"}:
                LobbySettings().updated(payload)
                return UpdateConfig(payload)
            case "draw", keys if keys == {"drawing", "attempt", "phase"}:
                view = self.state.view
                if (
                    view is None
                    or type(payload["attempt"]) is not int
                    or payload["attempt"] != view.attempt_id
                    or payload["phase"] != view.phase
                ):
                    raise ValueError("階段已切換，畫作未送出")
                return SubmitDrawing(drawing_from_payload(payload["drawing"]))
            case "vote", keys if keys == {"label"}:
                label = payload["label"]
                return CastVote(None if label is None else _text(label, 24))
            case "guess", keys if keys == {"text"}:
                return GuessWord(_text(payload["text"], 20))
            case "next", keys if not keys:
                return NextRound()
        raise ValueError("不支援的操作或欄位")


class WebServer(ThreadingHTTPServer):
    """Bounded LAN HTTP frontend with a separate runtime per paired browser."""

    daemon_threads = True

    def __init__(
        self,
        host: str,
        port: int,
        *,
        discovery_port: int,
        peer_port: int,
        players: int,
        idle_seconds: float = IDLE_SECONDS,
        discovery_host: str = "255.255.255.255",
        full_round: bool = False,
    ) -> None:
        self.host = lan_address(host)
        self.ports = tuple(range(peer_port, peer_port + players))
        self.full_round = full_round
        if (
            not 1 <= players <= 10
            or not 1 <= discovery_port <= 65535
            or not 1 <= peer_port <= self.ports[-1] <= 65535
            or discovery_port in self.ports
        ):
            raise ValueError("選擇一個探索埠及 1～10 個不重疊的玩家 UDP 埠")
        self.discovery_port = discovery_port
        self.targets = tuple((discovery_host, p) for p in (discovery_port, *self.ports))
        self.idle_seconds = idle_seconds
        self.code = secrets.token_hex(6)
        self.sessions: dict[str, _Session] = {}
        self.closing_ports: set[int] = set()
        self.pair_attempts: deque[float] = deque()
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(24)
        super().__init__((self.host, port), _Handler)
        self.authority = self.host if self.server_port == 80 else f"{self.host}:{self.server_port}"

    def process_request(self, request, client_address) -> None:
        """Refuse excess connections without allocating another HTTP thread."""
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        """Release the connection budget when the handler exits."""
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def get_request(self):
        """Apply a timeout to the HTTP socket."""
        request, address = super().get_request()
        request.settimeout(4)
        return request, address

    def _remove(self, token: str) -> _Session:
        session = self.sessions.pop(token)
        self.closing_ports.add(session.port)
        return session

    def _stop_session(self, session: _Session) -> None:
        session.runtime.stop()
        if not session.runtime.is_alive:
            with self.lock:
                self.closing_ports.discard(session.port)

    def service_actions(self) -> None:
        """Expire abandoned browser sessions without leaving LAN players behind."""
        now = time.monotonic()
        with self.lock:
            expired = [
                self._remove(token)
                for token, session in list(self.sessions.items())
                if now - session.seen >= self.idle_seconds or not session.runtime.is_alive
            ]
        for session in expired:
            self._stop_session(session)

    def server_close(self) -> None:
        """Close the listener and all remaining player runtimes."""
        super().server_close()
        with self.lock:
            sessions = [self._remove(token) for token in list(self.sessions)]
        for session in sessions:
            self._stop_session(session)

    def _pair(self, body: dict[str, Any], now: float) -> tuple[int, dict[str, Any]]:
        if _limited(self.pair_attempts, now, 30, 30):
            return HTTPStatus.TOO_MANY_REQUESTS, {"error": "配對過於頻繁，請稍候"}
        code = body.get("code")
        if (
            set(body) != {"code"}
            or not isinstance(code, str)
            or not code.isascii()
            or not secrets.compare_digest(code.strip(), self.code)
        ):
            return HTTPStatus.FORBIDDEN, {"error": "配對碼不正確"}
        occupied = self.closing_ports | {session.port for session in self.sessions.values()}
        port = next((port for port in self.ports if port not in occupied), None)
        if port is None:
            return HTTPStatus.SERVICE_UNAVAILABLE, {"error": "網頁玩家席位已滿"}
        token = secrets.token_urlsafe(32)
        self.sessions[token] = _Session(
            RuntimeOptions(
                discovery_port=port,
                browser_port=self.discovery_port,
                discovery_targets=self.targets,
                full_round=self.full_round,
            ),
            port,
        )
        return HTTPStatus.CREATED, {"token": token}


class _Handler(BaseHTTPRequestHandler):
    server: WebServer

    def log_message(self, format, *args):
        """Keep player data, tokens and request paths out of server logs."""

    def _reply(self, status: int, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; "
            "script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, data: dict[str, Any]) -> None:
        self._reply(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def do_GET(self) -> None:
        if self.headers.get_all("Host") != [self.server.authority]:
            self._json(HTTPStatus.FORBIDDEN, {"error": "請使用主機顯示的網址"})
        elif self.path in ASSETS:
            path, content_type = ASSETS[self.path]
            self._reply(HTTPStatus.OK, files(__package__).joinpath(path).read_bytes(), content_type)
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "找不到頁面"})

    def do_POST(self) -> None:
        if self.headers.get_all("Host") != [self.server.authority] or self.headers.get_all(
            "Origin"
        ) != [f"http://{self.server.authority}"]:
            self._json(HTTPStatus.FORBIDDEN, {"error": "請從遊戲頁面發出操作"})
            return
        paths = {"/api/pair", "/api/state", "/api/action", "/api/close"}
        if self.path not in paths:
            self._json(HTTPStatus.NOT_FOUND, {"error": "找不到操作"})
            return
        if self.headers.get_content_type() != "application/json" or self.headers.get(
            "Transfer-Encoding"
        ):
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "請傳送 JSON"})
            return
        lengths = self.headers.get_all("Content-Length", [])
        length = lengths[0] if len(lengths) == 1 else ""
        if not length.isascii() or not length.isdecimal() or len(length) > 9:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "缺少內容長度"})
            return
        size = int(length)
        if size > (MAX_BODY if self.path == "/api/action" else 1024):
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "操作資料過大"})
            return
        try:
            body = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError, RecursionError, TimeoutError:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "JSON 格式錯誤"})
            return
        self._json(*self._handle(body))

    def _handle(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        server = self.server
        now = time.monotonic()
        with server.lock:
            if self.path == "/api/pair":
                return server._pair(body, now)
            auth = self.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else ""
            session = server.sessions.get(token)
            if session is None:
                return HTTPStatus.UNAUTHORIZED, {"error": "工作階段已結束，請重新配對"}
            session.seen = now
            if self.path != "/api/close":
                return self._handle_session(session, body, now)
            if body:
                return HTTPStatus.BAD_REQUEST, {"error": "關閉操作不可帶欄位"}
            closing = server._remove(token)
        server._stop_session(closing)
        return HTTPStatus.OK, {}

    def _handle_session(self, session: _Session, body: dict[str, Any], now: float):
        polling = self.path == "/api/state"
        if _limited(session.polls if polling else session.actions, now, 40 if polling else 12, 8):
            return HTTPStatus.TOO_MANY_REQUESTS, {"error": "操作過於頻繁，請稍候"}
        session.sync()
        if polling:
            if body and (set(body) != {"revision"} or type(body["revision"]) is not int):
                return HTTPStatus.BAD_REQUEST, {"error": "狀態查詢不可指定玩家"}
            if body.get("revision") == session.revision:
                return HTTPStatus.OK, {
                    "revision": session.revision,
                    "seconds": session.clock.remaining(),
                }
            return HTTPStatus.OK, session.snapshot()
        try:
            command = session.command(body)
            session.commands.put_nowait(command)
        except ValueError, RecursionError:
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "操作格式有誤或已過期"}
        except queue.Full:
            return HTTPStatus.SERVICE_UNAVAILABLE, {"error": "請等待上一個操作完成"}
        if session.state.error:
            session.state.error = ""
            session.revision += 1
        return HTTPStatus.ACCEPTED, {}


def _words(view: Any) -> dict[str, str | None]:
    """題目、答案、提示的中文顯示（題庫是英文答案加中文別名，提示是「Fruit（水果）」）。"""
    reveal = getattr(view, "reveal", None)
    return {
        "my_text": word(getattr(view, "my_text", None)),
        "answer": word(getattr(reveal, "answer", None)),
        "hint": word(getattr(reveal, "hint", None)),
    }
