import json
from contextlib import contextmanager

import httpx
import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect


@contextmanager
def open_socket(base: str, token: str):
    with connect(base.replace("http", "ws") + "/api/ws") as socket:
        socket.send(json.dumps({"token": token}))
        yield socket


def next_event(socket, wanted: str) -> dict:
    while True:
        event = json.loads(socket.recv(timeout=5))
        if event["type"] == wanted:
            return event


def test_booking_on_one_server_reaches_a_browser_on_another(servers, token, day):
    first, second = servers
    with open_socket(second, token) as socket:
        next_event(socket, "ready")
        headers = {"Authorization": f"Bearer {token}"}
        body = {"doctor_id": 1, "date": day, "time": "11:00", "patient_name": "Ravi Patel"}
        created = httpx.post(f"{first}/api/appointments", json=body, headers=headers).json()
        expected = {"type": "changed", "doctor_id": 1, "date": day}
        assert next_event(socket, "changed") == expected  # no patient data in events

        httpx.post(f"{first}/api/appointments/{created['id']}/cancel", headers=headers)
        assert next_event(socket, "changed") == expected


def test_socket_without_a_valid_token_is_closed(servers):
    with open_socket(servers[0], "not-a-token") as socket:
        with pytest.raises(ConnectionClosed) as closed:
            socket.recv(timeout=5)
    assert closed.value.rcvd.code == 4401
