"""What Sarvam refuses, for the fakes that stand for it."""

from sarvamai.core.api_error import ApiError

EFFORTS = (None, "low", "medium", "high")


def as_105b_takes_it(request: dict) -> None:
    """`chat.completions` (/v1) refuses "none". On 27 December 2026 that made every message fail, and
    the tests hadn't noticed. Only /v2 takes it: "This month" and the voice plugin."""
    if request.get("reasoning_effort") not in EFFORTS:
        raise ApiError(status_code=400, body="Input should be 'low', 'medium' or 'high'")
