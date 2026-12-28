"""What the loudness of a microphone tells. Never what was said, and nothing of it is kept for longer
than some seconds."""

import time
from collections import deque

import numpy as np
from livekit import rtc

STEP = 0.05  # seconds
KEPT = 20  # seconds
# How loud, of 32,768. Browsers take out the noise of a room, so silence is close to nothing. No
# whisper is as quiet as this.
SILENT = 12
SILENT_FOR = 2.0  # seconds. Saaras needs the silence after a sentence, or it never ends it
BEFORE = 0.3  # seconds of what came before a sound are sent with it

# How alike the loudness of two microphones is when both hear the same person. Tried on 28 December
# 2026 with the recorded practice calls in 11 languages, through a made-up room: 98% of what a second
# microphone picked up was found, and of 1,500 pairs of people who talked at once, 1 was taken for one.
SAME = 0.8
SAME_IF_SHORT = 0.85  # below two seconds, where more looks alike by chance
SHORTEST = 1.0  # seconds
FLOOR = (
    60.0  # anything softer counts as this. Else the pauses would decide, where some send nothing
)
LATEST = 1.0  # by how much one may hear it later: through a loudspeaker, over the internet


def loudness(frame: rtc.AudioFrame) -> float:
    samples = np.frombuffer(frame.data, np.int16).astype(np.float64)
    return float(np.sqrt(np.mean(samples**2))) if len(samples) else 0.0


class Gate:
    """Silence isn't sent to Saaras. It costs as much as speech, and of twelve people eleven listen."""

    def __init__(self) -> None:
        self._quiet = 0.0
        self._before: deque[rtc.AudioFrame] = deque()

    def through(self, frame: rtc.AudioFrame, loud: float) -> list[rtc.AudioFrame]:
        if loud > SILENT:
            self._quiet = 0.0
            frames = [*self._before, frame]
            self._before.clear()
            return frames
        self._quiet += frame.duration
        if self._quiet <= SILENT_FOR:
            return [frame]
        self._before.append(frame)
        while sum(one.duration for one in self._before) > BEFORE:
            self._before.popleft()
        return []


class Levels:
    """How loud it was at one microphone, step by step."""

    def __init__(self) -> None:
        self._steps: dict[int, float] = {}

    def heard(self, loud: float, at: float | None = None) -> None:
        step = int((time.monotonic() if at is None else at) / STEP)
        self._steps[step] = max(loud, self._steps.get(step, 0.0))
        for old in list(self._steps):  # in the order they came
            if old >= step - KEPT / STEP:
                break
            del self._steps[old]

    def between(self, start: float, end: float, late: int = 0) -> np.ndarray:
        """`late`: the same stretch, so many steps earlier. It always has as many steps."""
        first, count = int(start / STEP) - late, int((end - start) / STEP)
        return np.array([self._steps.get(first + n, 0.0) for n in range(count)])


def is_from(mine: Levels, theirs: Levels, start: float, end: float) -> bool:
    """Whether my microphone only picked up somebody else: a relative beside me with a phone of their
    own, or their voice from my loudspeaker. It goes up and down as theirs does, and theirs is
    louder. That needs no words, so it works between any two languages."""
    if end - start < SHORTEST:
        return False
    enough = SAME if end - start >= 2 else SAME_IF_SHORT
    a = np.log(np.maximum(mine.between(start, end), FLOOR))
    if a.std() < 0.1:
        return False
    for late in range(-2, round(LATEST / STEP) + 1):
        b = np.log(np.maximum(theirs.between(start, end, late), FLOOR))
        if b.std() < 0.1 or b.mean() <= a.mean():
            continue
        if np.corrcoef(a, b)[0, 1] >= enough:
            return True
    return False
