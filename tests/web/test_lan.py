"""Real HTTP requests and TCP/UDP players, including the desktop queue entry point."""

import json
import queue
import socket
import threading
import time
from contextlib import ExitStack
from http.client import HTTPConnection

import pytest

from pretend2paint.common.app import CreateRoom, EnterRoom
from pretend2paint.core.flow import CastVote, GameServer, SubmitDrawing
from pretend2paint.core.flow.drawing_codec import drawing_from_payload
from pretend2paint.core.flow.events import GuessWord
from pretend2paint.runtime import RuntimeOptions, RuntimeThread
from pretend2paint.ui.app_logic import AppState
from pretend2paint.web.server import MAX_BODY, WebServer


def reserve_udp(count):
    for port in range(53000, 56000 - count, count):
        with ExitStack() as stack:
            try:
                for candidate in range(port, port + count):
                    sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
                    sock.bind(("", candidate))
            except OSError:
                continue
            return port
    raise RuntimeError("No test UDP range")


class Browser:
    def __init__(self, server):
        self.server = server
        self.token = ""

    def request(self, path, body=None, *, origin=None, declared_size=None):
        host = self.server.authority
        headers = {
            "Content-Type": "application/json",
            "Origin": origin if origin is not None else f"http://{host}",
            "Authorization": "Bearer " + self.token,
        }
        if declared_size is not None:
            headers["Content-Length"] = str(declared_size)
        http = HTTPConnection(host, timeout=5)
        try:
            http.request("POST", path, json.dumps(body or {}), headers)
            response = http.getresponse()
            data = response.read()
            assert response.getheader("Cache-Control") == "no-store"
            return response.status, json.loads(data)
        finally:
            http.close()

    def pair(self):
        status, response = self.request("/api/pair", {"code": self.server.code})
        assert status == 201
        self.token = response["token"]
        return self

    def state(self):
        status, response = self.request("/api/state")
        assert status == 200, response
        return response

    def command(self, action, **payload):
        status, response = self.request("/api/action", {"action": action, "payload": payload})
        assert status == 202, response


def wait_for(check, timeout=9):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.23)
    raise AssertionError("Timed out waiting for player state")


@pytest.fixture
def web_server():
    start = reserve_udp(5)
    with WebServer(
        "127.0.0.1",
        0,
        discovery_port=start,
        peer_port=start + 1,
        players=3,
        discovery_host="127.255.255.255",
    ) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1})
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def picture(i):
    return {"strokes": [{"color": "#123456", "width": 0.02, "points": [[i / 5, 0.25]]}]}


@pytest.mark.parametrize("galleries", [False, True], ids=["production", "synthetic-only"])
def test_mixed_room_with_three_http_players_and_one_desktop(web_server, galleries, monkeypatch):
    if galleries:
        allowed = {drawing_from_payload(picture(i)) for i in range(4)}
        monkeypatch.setattr(
            GameServer, "_gallery_permitted", lambda self: set(self._drawings.values()) == allowed
        )

    browsers = [Browser(web_server).pair() for _ in range(3)]
    desktop_out, desktop_in = queue.Queue(), queue.Queue()
    desktop_view = AppState()
    desktop = RuntimeThread(
        desktop_out,
        desktop_in,
        RuntimeOptions(
            discovery_port=web_server.discovery_port,
            discovery_targets=web_server.targets,
            listen_host="127.0.0.1",
        ),
    )
    desktop.start()

    def tk():
        while not desktop_in.empty():
            desktop_view.apply(desktop_in.get_nowait())
        return desktop_view

    try:
        host, *guests = browsers
        host.command("create", name="Adapter", nickname="Browser 1")
        initial = wait_for(lambda: host.state()["room_port"])
        for i, guest in enumerate(guests, 2):
            discovered = wait_for(lambda g=guest: g.state()["rooms"])
            guest.command("join", nickname=f"Browser {i}", room=discovered[0]["id"])
        desktop_out.put(EnterRoom("Desktop", address=f"127.0.0.1:{initial}"))
        wait_for(lambda: tk().view and len(tk().view.players) == 4)
        wait_for(lambda: all(b.state()["view"]["can_start"] for b in [host]))
        host.command(
            "settings",
            rounds=1,
            phase_seconds={
                "deal": 1,
                "drawing": 4,
                "spy_action": 4,
                "reveal": 1,
                "voting": 7,
                "spy_guess": 5,
            },
        )
        wait_for(lambda: host.state()["view"]["settings"]["rounds"] == 1)
        host.command("start")

        def states(phase):
            result = [b.state() for b in browsers]
            if (
                tk().view
                and tk().view.phase == phase
                and all(s["view"] and s["view"]["phase"] == phase for s in result)
            ):
                return result
            return None

        views = wait_for(lambda: states("drawing"))
        assert len({s["me"] for s in views} | {tk().room.my_id}) == 4
        roles = [s["view"]["my_role"] for s in views] + [tk().view.my_role]
        (spy,) = [i for i, role in enumerate(roles) if role == "spy"]
        texts = [s["view"]["my_text"] for s in views] + [tk().view.my_text]
        (answer,) = {text for i, text in enumerate(texts) if i != spy}
        assert texts[spy] != answer
        for i in range(4):
            if i == spy:
                continue
            if i == 3:
                desktop_out.put(SubmitDrawing(drawing_from_payload(picture(i))))
            else:
                browsers[i].command("draw", drawing=picture(i), attempt=1, phase="drawing")
        wait_for(
            lambda: all(
                (tk().view.my_submitted if i == 3 else browsers[i].state()["view"]["my_submitted"])
                for i in range(4)
                if i != spy
            )
        )
        spy_views = wait_for(lambda: states("spy_action"))
        if spy == 3:
            wait_for(lambda: tk().view.reference)
            desktop_out.put(SubmitDrawing(drawing_from_payload(picture(spy))))
            wait_for(lambda: tk().view.my_submitted)
        else:
            wait_for(lambda: browsers[spy].state()["view"]["reference"])
            browsers[spy].command("draw", drawing=picture(spy), attempt=1, phase="spy_action")
            wait_for(lambda: browsers[spy].state()["view"]["drawing_result"] == [1, True])
        assert all(s["view"]["reference"] is None for i, s in enumerate(spy_views) if i != spy)

        if not galleries:
            time.sleep(6.1)
            for browser in browsers:
                view = browser.state()["view"]
                assert view["phase"] == "spy_action" and not view["gallery"] and not view["reveal"]
            departing = guests[0]
            assert departing.request("/api/close")[0] == 200
            final = wait_for(lambda: view if (view := host.state()["view"])["game_over"] else None)
            assert final["last_round"]["status"] == "void_disconnect"
            assert final["reveal"] is None and final["game_over"] == "not_enough_players"
            assert departing.request("/api/state")[0] == 401
            return

        galleries_web = wait_for(lambda: states("voting"))
        for i in range(4):
            if i == spy:
                continue
            if i == 3:
                (target,) = [
                    item.label
                    for item in tk().view.gallery
                    if item.drawing == drawing_from_payload(picture(spy))
                ]
                desktop_out.put(CastVote(target))
            else:
                view = galleries_web[i]["view"]
                (target,) = [
                    item["label"] for item in view["gallery"] if item["drawing"] == picture(spy)
                ]
                assert all(set(item) == {"label", "drawing"} for item in view["gallery"])
                assert target in view["vote_options"]
                browsers[i].command("vote", label=target)
        wait_for(lambda: states("spy_guess"))
        if spy == 3:
            desktop_out.put(GuessWord(answer))
        else:
            browsers[spy].command("guess", text=answer)
        final = wait_for(
            lambda: view if (view := host.state()["view"])["game_over"] == "finished" else None
        )
        assert final["reveal"]["guess_correct"] is True
        assert len(final["ranking"]) == 4
    finally:
        desktop.stop()
        assert not desktop.is_alive


def test_pairing_origin_limits_and_session_boundaries(web_server):
    a, b = Browser(web_server).pair(), Browser(web_server).pair()
    assert a.token != b.token and len(a.token) > 30
    assert Browser(web_server).request("/api/state")[0] == 401
    assert Browser(web_server).request("/api/pair", {"code": "wrong"})[0] == 403
    assert a.request("/api/state", origin="http://example.test")[0] == 403
    assert a.request("/api/state", {"player_id": b.token})[0] == 400
    assert (
        a.request("/api/action", {"action": "start", "payload": {"player_id": b.token}})[0] == 422
    )
    assert a.request("/api/action", declared_size=MAX_BODY + 1)[0] == 413
    a.command("create", nickname="Actual player", name="Private room")
    state = wait_for(lambda: state if (state := a.state())["view"] else None)
    assert b.state()["view"] is None
    assert a.request("/api/state", {"revision": state["revision"]})[1].keys() == {
        "revision",
        "seconds",
    }
    for _ in range(14):
        status, _ = a.request("/api/action", {"action": "unknown", "payload": {}})
    assert status == 429
    assert a.request("/api/close")[0] == 200
    assert a.request("/api/state")[0] == 401
    with web_server.lock:
        session = web_server.sessions[b.token]
        session.seen -= web_server.idle_seconds
    wait_for(lambda: not session.runtime.is_alive)
    assert b.request("/api/state")[0] == 401


def test_desktop_and_browser_can_share_discovery_without_sharing_tcp_players(web_server):
    guest = Browser(web_server).pair()
    desktop_out, desktop_in = queue.Queue(), queue.Queue()
    desktop = RuntimeThread(
        desktop_out,
        desktop_in,
        RuntimeOptions(
            discovery_port=web_server.discovery_port,
            discovery_targets=web_server.targets,
        ),
    )
    desktop.start()
    try:
        desktop_out.put(CreateRoom("Desktop owner", "Desktop"))
        room = wait_for(lambda: guest.state()["rooms"])[0]
        guest.command("join", room=room["code"], nickname="Browser")
        joined = wait_for(
            lambda: s if (s := guest.state())["view"] and len(s["view"]["players"]) == 2 else None
        )
        assert joined["me"] != joined["host"] == room["id"]
    finally:
        desktop.stop()
