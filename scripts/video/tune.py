"""The music and the small sounds of the film. All of it is worked out here, so nobody's music is
used."""

import numpy as np

RATE = 48000
BEAT = 60 / 112
A4 = 440.0
# Four bars, from C: the low note, and the chord above it.
CHORDS = [
    (48, (60, 64, 67, 72)),
    (43, (59, 62, 67, 71)),
    (45, (60, 64, 69, 72)),
    (41, (60, 65, 69, 72)),
]
MELODY = [76, 0, 79, 76, 0, 74, 72, 74, 74, 0, 71, 74, 0, 79, 78, 74]
MELODY += [72, 0, 76, 81, 0, 79, 76, 72, 77, 76, 0, 72, 74, 0, 76, 0]


def pitch(note: int) -> float:
    return A4 * 2 ** ((note - 69) / 12)


def pluck(note: int, seconds: float = 1.2, soft: float = 0.496) -> np.ndarray:
    """A plucked string: noise going round a loop that softens it."""
    size = int(RATE / pitch(note))
    loop = np.random.default_rng(note).uniform(-1, 1, size)
    loop = (loop + np.roll(loop, 1) + np.roll(loop, 2)) / 3
    rounds = []
    for _ in range(int(seconds * pitch(note))):
        rounds.append(loop)
        loop = soft * (loop + np.roll(loop, 1))
    wave = np.concatenate(rounds)
    return wave * np.linspace(1, 0, len(wave)) ** 0.5


def bell(high: float, seconds: float = 0.9) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    parts = [(1, 1.0, 5), (2.76, 0.35, 9), (5.4, 0.12, 16)]
    return sum(a * np.sin(2 * np.pi * high * k * t) * np.exp(-d * t) for k, a, d in parts)


def pop(high: float) -> np.ndarray:
    t = np.arange(int(0.12 * RATE)) / RATE
    return np.sin(2 * np.pi * (high * t + 900 * t**2)) * np.exp(-38 * t) * np.minimum(1, t * 900)


def whoosh(seconds: float) -> np.ndarray:
    count = int(seconds * RATE)
    noise = np.random.default_rng(3).normal(0, 1, count)
    # A band of noise that rises and falls, from the difference of two running means.
    low = np.convolve(noise, np.ones(60) / 60, "same")
    high = np.convolve(noise, np.ones(9) / 9, "same")
    return (high - low) * np.sin(np.pi * np.linspace(0, 1, count)) ** 2


def ringing(seconds: float) -> np.ndarray:
    """A phone that rings: a small tune, again and again."""
    wave = np.zeros(int((seconds + 0.5) * RATE))
    notes = [76, 79, 84, 79, 76, 79, 84, 0, 0, 0]
    for at in range(int(seconds / 0.12)):
        if note := notes[at % len(notes)]:
            one = bell(pitch(note), 0.4)
            start = int(at * 0.12 * RATE)
            one = one[: len(wave) - start]
            wave[start : start + len(one)] += one
    return wave[: int(seconds * RATE)] * np.minimum(
        1, np.linspace(seconds * 20, 0, int(seconds * RATE))
    )


def drum(high: float, low: float, seconds: float) -> np.ndarray:
    """A soft hand drum: a tone that falls."""
    t = np.arange(int(seconds * RATE)) / RATE
    tone = low + (high - low) * np.exp(-30 * t)
    return np.sin(2 * np.pi * np.cumsum(tone) / RATE) * np.exp(-t * 6 / seconds)


def shaker() -> np.ndarray:
    noise = np.diff(np.random.default_rng(5).normal(0, 1, int(0.07 * RATE) + 1))
    return noise * np.exp(-np.linspace(0, 6, len(noise))) * 0.4


def clap() -> np.ndarray:
    noise = np.random.default_rng(9).normal(0, 1, int(0.16 * RATE))
    noise = noise - np.convolve(noise, np.ones(30) / 30, "same")
    return noise * np.exp(-np.linspace(0, 8, len(noise)))


def music(seconds: float, begins: float, ends: float, rate: int) -> np.ndarray:
    """A few lonely notes until `begins`, then the whole band, and at `ends` once more from the top."""
    assert rate == RATE
    track = np.zeros(int(seconds * RATE) + RATE * 3)

    def add(when: float, wave: np.ndarray, loud: float) -> None:
        start = int(when * RATE)
        if start < len(track):
            wave = wave[: len(track) - start]
            track[start : start + len(wave)] += wave * loud

    for at, note in enumerate([69, 72, 76, 72, 69, 71, 67, 64]):
        when = at * BEAT * 1.25
        if when < begins - 0.4:
            add(when, pluck(note, 1.8), 0.34)
    strings = {note: pluck(note) for _, chord in CHORDS for note in chord}
    tops = {note: pluck(note, 1.0) for note in set(MELODY) if note}
    lows = {}
    for low, _ in CHORDS:
        deep, above = pluck(low - 12, 1.1, 0.499), pluck(low, 1.1)
        both = min(len(deep), len(above))
        lows[low] = deep[:both] + above[:both] * 0.5
    parts = drum(150, 52, 0.28), drum(330, 190, 0.16), shaker(), clap()
    kick, tap, shake, hands = parts
    for start, stop in ((begins, ends), (ends, seconds)):
        step = 0
        while (when := start + step * BEAT / 2) < stop - 0.05:
            bar, place = step // 8 % 4, step % 8
            low, chord = CHORDS[bar]
            turn = step // 32
            if place in (0, 3, 6):
                add(when, lows[low], 0.42 if place == 0 else 0.26)
            for at, note in enumerate(chord):  # a strum on the off beats
                if place in (2, 5, 7):
                    add(when + at * 0.012, strings[note], 0.12)
            add(when, strings[chord[step * 3 % 4]], 0.16)
            if (turn % 2 or start == ends) and (note := MELODY[step % 32]):
                add(when, tops[note], 0.26)
            if place in (0, 4):
                add(when, kick, 0.5)
            if place in (3, 5, 6):
                add(when, tap, 0.2)
            if place in (2, 6):
                add(when, hands, 0.09)
            add(when + (0.02 if place % 2 else 0), shake, 0.08 if place % 2 else 0.05)
            step += 1
    return track * 0.42
