import json
import pytest
from app import app, state, lock, process_message, on_connect, on_disconnect


@pytest.fixture(autouse=True)
def reset_state():
    with lock:
        state["connected"] = False
        for sensor in state["sensors"]:
            state["sensors"][sensor]["data"] = {}
            state["sensors"][sensor]["updated"] = None


def test_valid_payloads_all_five_topics():
    cases = [
        ("arduino/thermo", {"temperature": 23.5, "humidity": 48.0}),
        ("arduino/distance", {"distance_mm": 152.0}),
        ("arduino/knob", {"value": 12, "pressed": True}),
        ("arduino/movement", {"roll": 0.5, "pitch": -1.2, "yaw": 0.0}),
        ("arduino/buttons", {"A": True, "B": False, "C": True}),
    ]
    for topic, payload in cases:
        sensor = topic.split("/")[1]
        process_message(topic, json.dumps(payload).encode("utf-8"))
        with lock:
            assert state["sensors"][sensor]["data"] == payload
            assert isinstance(state["sensors"][sensor]["updated"], float)


def test_malformed_and_nondict_json_ignored():
    process_message("arduino/thermo", b"{broken_json")
    process_message("arduino/distance", b"\xff\xfe")
    process_message("arduino/knob", b"[1, 2, 3]")
    process_message("arduino/buttons", b'"just a string"')

    with lock:
        for sensor in state["sensors"]:
            assert state["sensors"][sensor]["data"] == {}
            assert state["sensors"][sensor]["updated"] is None


def test_unsupported_topics_ignored():
    process_message("other/thermo", json.dumps({"temperature": 30.0}).encode("utf-8"))
    process_message("arduino/unknown", json.dumps({"x": 1}).encode("utf-8"))

    with lock:
        for sensor in state["sensors"]:
            assert state["sensors"][sensor]["data"] == {}
            assert state["sensors"][sensor]["updated"] is None


def test_mqtt_connection_callbacks():
    on_connect(type("DummyClient", (), {"subscribe": lambda *a, **kw: None})(), None, None, 0, None)
    assert state["connected"] is True

    on_disconnect(None, None, None, 0, None)
    assert state["connected"] is False


def test_index_route_returns_200():
    client = app.test_client()
    response = client.get("/")
    assert response.status_code == 200
    assert b"/api/sensors" in response.data


def test_api_sensors_route_structure_and_retrieval():
    process_message("arduino/thermo", json.dumps({"temperature": 24.1, "humidity": 50.0}).encode("utf-8"))
    client = app.test_client()
    response = client.get("/api/sensors")
    assert response.status_code == 200

    data = response.get_json()
    assert data["connected"] is False
    assert data["broker"] == "192.168.232.253:1883"
    assert set(data["sensors"].keys()) == {"thermo", "distance", "knob", "movement", "buttons"}
    assert data["sensors"]["thermo"]["data"] == {"temperature": 24.1, "humidity": 50.0}
