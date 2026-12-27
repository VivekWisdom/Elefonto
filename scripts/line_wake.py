"""How long the phone line takes to answer, which matters when the server has been asleep: Sarvam
waits 5 seconds for `/api/line/start`.

    uv run --project backend scripts/line_wake.py [--url http://localhost:8000]

It asks without the secret, so it is refused (403) and nothing else happens. It asks once, then
twice more, and prints the three times. Against the live site, run it once: only the first try
finds the server asleep.
"""

import argparse
import time

import httpx

from elefonto.config import app_site

TRIES = 3


def wake(url: str, transport: httpx.BaseTransport | None = None) -> list[float]:
    """The seconds each try took, each on a new connection, as a new caller's."""
    times = []
    for _ in range(TRIES):
        with httpx.Client(transport=transport, timeout=30) as http:
            started = time.perf_counter()
            try:
                status = http.post(f"{url.rstrip('/')}/api/line/start", json={}).status_code
            except httpx.HTTPError as error:
                raise SystemExit(f"No answer ({type(error).__name__})") from None
            times.append(time.perf_counter() - started)
        if status != 403:  # its body is never read: it might say something about a caller
            raise SystemExit(f"Not refused: HTTP {status}. Without a phone line it is 404.")
    return times


def lines(times: list[float]) -> list[str]:
    return [f"{seconds:.2f} s" for seconds in times]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Time the phone line's first request")
    parser.add_argument("--url", default=app_site())
    print(*lines(wake(parser.parse_args().url)), sep="\n")
