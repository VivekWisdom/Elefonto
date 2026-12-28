"""No test reaches a real service, whatever it forgot to replace (`conftest.py`)."""

import asyncio
import socket

import httpx
import pytest

from . import conftest


@pytest.fixture
def noticed():
    """What would have failed this test. Emptied, because here it is meant."""
    yield conftest.tried
    conftest.tried.clear()


@pytest.mark.parametrize(
    "url", ["https://api.sarvam.ai/x", "http://203.0.113.7/x", "http://127.0.0.1:9"]
)
def test_a_request_goes_nowhere_and_is_noticed(noticed, url):
    async def ask():
        async with httpx.AsyncClient() as http:
            await http.get(url)

    for go in (lambda: asyncio.run(ask()), lambda: httpx.get(url)):
        noticed.clear()
        with pytest.raises(httpx.ConnectError):
            go()
        assert noticed


def test_so_do_the_ways_below_it(noticed):
    there = ("203.0.113.7", 443)
    with socket.socket() as one, socket.socket(type=socket.SOCK_DGRAM) as other:
        for go in (
            lambda: one.connect(there),
            lambda: one.connect_ex(there),
            lambda: other.sendto(b"x", there),
            lambda: socket.create_connection(there),
            lambda: socket.getaddrinfo("example.com", 443),
        ):
            noticed.clear()
            with pytest.raises(OSError, match="a test wanted to reach"):
                go()
            assert len(noticed) == 1


def test_a_port_on_this_computer_still_works():
    async def scenario():
        async def answer(_reader, writer):
            writer.write(b"HTTP/1.1 204 No Content\r\n\r\n")
            await writer.drain()
            writer.close()

        async with await asyncio.start_server(answer, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with httpx.AsyncClient() as http:
                return (await http.get(f"http://localhost:{port}/")).status_code

    assert asyncio.run(scenario()) == 204
