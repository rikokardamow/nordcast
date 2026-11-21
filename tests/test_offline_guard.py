"""The suite is offline: a connection beyond this machine fails by name."""

import socket

import httpx
import pytest


def test_a_remote_connection_is_refused():
    with (
        socket.socket() as s,
        pytest.raises(RuntimeError, match="offline suite: refused connection"),
    ):
        s.connect(("93.184.216.34", 443))


def test_a_remote_name_lookup_is_refused():
    with pytest.raises(RuntimeError, match="offline suite: refused name lookup"):
        socket.getaddrinfo("api.energidataservice.dk", 443)


def test_an_http_call_to_the_live_api_is_refused():
    with pytest.raises(RuntimeError, match="offline suite"):
        httpx.get("https://api.energidataservice.dk/dataset/ImbalancePrice")


def test_this_machine_is_still_reachable():
    assert socket.getaddrinfo("127.0.0.1", 44332)
