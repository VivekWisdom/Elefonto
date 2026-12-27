"""`scripts/line_wake.py` times the phone line's first request. Nothing is sent from here."""

import httpx
import pytest

from elefonto.config import app_site

from .scripts import script

wake = script("line_wake")


def test_it_asks_three_times_without_the_secret():
    seen = []

    def refuse(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(403)

    times = wake.wake(app_site(), httpx.MockTransport(refuse))
    assert len(times) == 3 and all(seconds >= 0 for seconds in times)
    for request in seen:
        assert (request.method, str(request.url)) == ("POST", f"{app_site()}/api/line/start")
        assert "authorization" not in request.headers
        assert request.content == b"{}"


@pytest.mark.parametrize("status", [200, 404, 500])
def test_anything_but_a_refusal_stops_it(status):
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(status, json={"user_name": "x"})

    with pytest.raises(SystemExit, match=str(status)) as stopped:
        wake.wake(app_site(), httpx.MockTransport(answer))
    assert len(asked) == 1 and "user_name" not in str(stopped.value)


def test_it_prints_only_the_times():
    assert wake.lines([1.234, 0.5, 0.25]) == ["1.23 s", "0.50 s", "0.25 s"]
