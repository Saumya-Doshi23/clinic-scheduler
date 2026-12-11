import json
from contextlib import contextmanager

import pytest
from helpers import book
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


def test_booking_on_one_server_reaches_a_browser_on_another(servers, new_patient, day):
    patient = new_patient()
    with open_socket(servers[1], patient.token) as socket:
        next_event(socket, "ready")
        book(patient, day, "11:00")  # goes to the first server
        # The event carries no patient data.
        assert next_event(socket, "changed") == {"type": "changed", "doctor_id": 1, "date": day}


def test_socket_without_a_valid_token_is_closed(servers):
    with open_socket(servers[0], "not-a-token") as socket, pytest.raises(ConnectionClosed) as closed:
        socket.recv(timeout=5)
    assert closed.value.rcvd.code == 4401
