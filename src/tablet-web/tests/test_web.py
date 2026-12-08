import http.client
import json
import time

import pytest

from interfaces import Band, Drink, TemperatureReading
from menu import MENU, menu_json
from web.server import TabletServer
from web.web_bridge import WebBridge

HOT = TemperatureReading(92.0, Band.GREEN, None, True)
COLD = TemperatureReading(61.25, Band.YELLOW, 7, True)


def menu_ready(bridge):
    bridge.presence_changed(True)
    bridge.temperature_changed(HOT)


# ---- WebBridge -----------------------------------------------------------------
def test_bridge_state_follows_events_and_choose_screen():
    bridge = WebBridge()
    assert bridge.snapshot()["screen"] == "sleep"
    bridge.presence_changed(True)
    assert bridge.snapshot()["screen"] == "wait"
    bridge.temperature_changed(COLD)
    state = bridge.snapshot()
    assert (state["temp_f"], state["band"], state["minutes_left"], state["orders_open"]) == \
        (61.2, "yellow", 7, False)
    bridge.temperature_changed(HOT)
    assert bridge.snapshot()["screen"] == "menu"
    bridge.error("Temperature control failed - please call staff")
    assert bridge.snapshot()["screen"] == "error"
    bridge.reset()
    state = bridge.snapshot()
    assert state["error"] is None and state["temp_f"] is None and state["screen"] == "wait"


def test_bridge_messages_are_json_and_snapshot_comes_first():
    bridge = WebBridge()
    bridge.presence_changed(True)
    q = bridge.subscribe()
    bridge.step_started("Turning")
    first, second = json.loads(q.get_nowait()), json.loads(q.get_nowait())
    assert first["event"] == "snapshot" and first["state"]["awake"] is True
    assert second["event"] == "step_started"
    assert second["args"] == {"name": "Turning", "index": 1}
    bridge.close()
    assert q.get_nowait() is None


def test_bridge_order_only_from_menu_and_busy_until_ready():
    bridge = WebBridge(ready_seconds=0.05)
    submitted = []
    submit = lambda drink: submitted.append(drink) or True   # noqa: E731
    assert bridge.order(Drink(0, "x"), submit) is False      # asleep: not the menu
    menu_ready(bridge)
    assert bridge.order(Drink(2, "Brown sugar"), submit) is True
    assert submitted == [Drink(2, "Brown sugar")]
    state = bridge.snapshot()
    assert state["screen"] == "making" and state["drink"] == 2
    bridge.step_started("Turning")
    bridge.step_started("Pouring tea")
    assert bridge.snapshot()["steps"] == ["Turning", "Pouring tea"]
    bridge.drink_ready()
    assert bridge.snapshot()["screen"] == "ready"
    time.sleep(0.2)
    assert bridge.snapshot()["screen"] == "menu"


def test_bridge_rejected_submit_and_failure():
    bridge = WebBridge()
    menu_ready(bridge)
    assert bridge.order(Drink(0, "x"), lambda d: False) is False
    assert bridge.snapshot()["busy"] is False
    bridge.order(Drink(0, "x"), lambda d: True)
    bridge.drink_failed("Something went wrong - please call staff")
    state = bridge.snapshot()
    assert state["screen"] == "error" and state["busy"] is False


def test_bridge_touch_wakes_for_a_while():
    now = [100.0]
    bridge = WebBridge(touch_awake_s=60, clock=lambda: now[0])
    bridge.touch()
    assert bridge.snapshot()["screen"] == "wait"
    now[0] += 61
    assert bridge.snapshot()["screen"] == "sleep"
    bridge.close()


# ---- server ----------------------------------------------------------------------
@pytest.fixture
def served():
    bridge = WebBridge(sim=True)
    submitted = []
    presence = []
    server = TabletServer(("127.0.0.1", 0), bridge,
                          lambda drink: submitted.append(drink) or True, presence.append)
    server.start()
    yield server, bridge, submitted, presence
    server.stop()


def request(server, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    conn.request(method, path, body=None if body is None else json.dumps(body),
                 headers={"Content-Type": "application/json"})
    response = conn.getresponse()
    data = response.read()
    conn.close()
    return response.status, data


def test_menu_json_matches_menu_py(served):
    server = served[0]
    status, data = request(server, "GET", "/menu.json")
    assert status == 200
    assert json.loads(data) == menu_json()
    assert [t["name"] for t in json.loads(data)] == [t.name for t in MENU]


def test_order_calls_submit(served):
    server, bridge, submitted, _ = served
    menu_ready(bridge)
    status, data = request(server, "POST", "/order", {"index": 1})
    assert status == 200 and json.loads(data) == {"accepted": True}
    assert submitted == [Drink(1, MENU[1].name)]
    status, data = request(server, "POST", "/order", {"index": 1})   # now busy
    assert json.loads(data) == {"accepted": False}
    status, _ = request(server, "POST", "/order", {"index": 9})
    assert status == 400


def test_page_static_and_sim_presence(served):
    server, _, _, presence = served
    status, data = request(server, "GET", "/")
    assert status == 200 and b"<canvas" in data
    assert request(server, "GET", "/static/app.js")[0] == 200
    assert request(server, "GET", "/static/../server.py")[0] == 404
    assert request(server, "POST", "/sim/presence", {"close": True})[0] == 200
    assert presence == [True]


def test_assets_json_lists_committed_art(served):
    status, data = request(served[0], "GET", "/assets.json")
    names = json.loads(data)
    assert status == 200 and "lantern.png" in names and "cat_sheet.json" in names
    assert request(served[0], "GET", "/static/assets/lantern.png")[0] == 200


def test_events_first_message_is_snapshot(served):
    server, bridge, _, _ = served
    bridge.presence_changed(True)
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    conn.request("GET", "/events")
    response = conn.getresponse()
    assert response.getheader("Content-Type").startswith("text/event-stream")
    line = b""
    while not line.startswith(b"data: "):
        line = response.fp.readline()
    message = json.loads(line[len(b"data: "):])
    assert message["event"] == "snapshot"
    assert message["state"]["screen"] == "wait"
    conn.close()
