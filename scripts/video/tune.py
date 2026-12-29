"""The music and the small sounds of the film. All of it is worked out here, so nobody's music is
used. Everything is stereo: an array with two columns."""

import numpy as np

RATE = 48000
BEAT = 60 / 108
A4 = 440.0
# Eight bars in D: the low note, and the chord above it.
CHORDS = [
    (38, (62, 66, 69, 76)),
    (45, (61, 64, 69, 76)),
    (47, (62, 66, 71, 74)),
    (43, (62, 67, 71, 74)),
    (38, (62, 66, 69, 78)),
    (45, (61, 64, 69, 73)),
    (43, (59, 62, 67, 74)),
    (45, (61, 64, 69, 73)),
]
# Eighths. 0 is silence.
MELODY = [78, 0, 0, 76, 74, 0, 69, 0, 73, 0, 74, 76, 0, 0, 0, 0]
MELODY += [78, 0, 0, 79, 78, 0, 74, 0, 71, 0, 74, 76, 74, 0, 0, 0]
MELODY += [81, 0, 0, 79, 78, 0, 74, 0, 76, 0, 78, 76, 0, 0, 73, 0]
MELODY += [74, 0, 71, 0, 74, 0, 78, 0, 76, 0, 0, 0, 0, 0, 0, 0]


def pitch(note: float) -> float:
    return A4 * 2 ** ((note - 69) / 12)


def moment(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def piano(note: int, seconds: float = 2.6, hard: float = 0.5) -> np.ndarray:
    """A piano with felt before its strings: few overtones, that die away first."""
    t, base = moment(seconds), pitch(note)
    wave = np.zeros_like(t)
    for k in range(1, 9):
        high = base * k * np.sqrt(1 + 0.0004 * k * k)
        if high > 9000:
            break
        loud = np.exp(-(k - 1) * (1.25 - 0.75 * hard)) / k**0.4
        for off in (0.9994, 1.0006):  # two strings, a little apart
            wave += (
                loud
                * np.sin(2 * np.pi * high * off * t)
                * np.exp(-t * (1.1 + 0.55 * k + base / 700))
            )
    knock = np.random.default_rng(note).normal(0, 1, len(t)) * np.exp(-t * 160)
    knock = np.convolve(knock, np.ones(40) / 40, "same")
    wave = (wave * 0.5 + knock * 0.5) * np.minimum(1, t * 260)
    return wave * np.minimum(1, (seconds - t) * 8)


def pluck(note: int, seconds: float = 1.1, soft: float = 0.496) -> np.ndarray:
    """A plucked string: noise going round a loop that softens it."""
    size = int(RATE / pitch(note))
    loop = np.random.default_rng(note).uniform(-1, 1, size)
    for _ in range(3):
        loop = (loop + np.roll(loop, 1)) / 2
    rounds = []
    for _ in range(int(seconds * pitch(note))):
        rounds.append(loop)
        loop = soft * (loop + np.roll(loop, 1))
    wave = np.concatenate(rounds)
    return wave * np.linspace(1, 0, len(wave)) ** 0.5


def pad(notes, seconds: float) -> np.ndarray:
    """Soft strings that swell, wide between left and right."""
    t = moment(seconds)
    sides = []
    for side in (-1, 1):
        wave = np.zeros_like(t)
        for i, note in enumerate(notes):
            for off in (-0.07, 0.0, 0.07):
                high = pitch(note + off * (1 + 0.4 * side))
                sway = 1.4 * np.sin(2 * np.pi * (0.21 + 0.05 * i) * t + side + off * 40)
                for k in (1, 2, 3):
                    wave += np.sin(2 * np.pi * high * k * t + sway * 0.6 * k + i) / k**2.2
        sides.append(wave)
    shape = np.minimum(1, t / 0.7) * np.minimum(1, (seconds - t) / 0.7)
    return np.stack(sides, 1) * shape[:, None] / (3 * len(notes))


def bass(note: int, seconds: float = 0.5) -> np.ndarray:
    t = moment(seconds)
    wave = np.sin(2 * np.pi * pitch(note) * t) + 0.35 * np.sin(4 * np.pi * pitch(note) * t)
    wave = np.tanh(1.6 * wave) + 0.12 * np.sin(6 * np.pi * pitch(note) * t) * np.exp(-9 * t)
    return wave * np.minimum(1, t * 220) * np.minimum(1, (seconds - t) * 22) * np.exp(-1.6 * t)


def drum(high: float, low: float, seconds: float, falls: float = 30) -> np.ndarray:
    """A hand drum: a tone that falls, and the touch of the hand."""
    t = moment(seconds)
    tone = low + (high - low) * np.exp(-falls * t)
    touch = np.random.default_rng(int(high)).normal(0, 1, len(t)) * np.exp(-t * 320) * 0.35
    return np.sin(2 * np.pi * np.cumsum(tone) / RATE) * np.exp(-t * 6 / seconds) + touch


def hiss(seconds: float, falls: float, seed: int) -> np.ndarray:
    noise = np.diff(np.random.default_rng(seed).normal(0, 1, int(seconds * RATE) + 1))
    return noise * np.exp(-np.linspace(0, falls, len(noise))) * 0.4


def clap() -> np.ndarray:
    wave = np.zeros(int(0.24 * RATE))
    for at, late in enumerate((0, 0.011, 0.023)):
        noise = np.random.default_rng(9 + at).normal(0, 1, int(0.17 * RATE))
        noise = np.convolve(noise, np.ones(4) / 4, "same") - np.convolve(
            noise, np.ones(34) / 34, "same"
        )
        start = int(late * RATE)
        wave[start : start + len(noise)] += noise * np.exp(-np.linspace(0, 9, len(noise)))
    return wave


# --- small sounds


def bell(note: float, seconds: float = 1.3) -> np.ndarray:
    t, high = moment(seconds), pitch(note)
    parts = [(1, 1.0, 4), (2.76, 0.3, 8), (5.4, 0.1, 15)]
    wave = sum(a * np.sin(2 * np.pi * high * k * t) * np.exp(-d * t) for k, a, d in parts)
    return wave * np.minimum(1, t * 700)


def chime(*notes: int) -> np.ndarray:
    wave = np.zeros(int((1.4 + 0.09 * len(notes)) * RATE))
    for at, note in enumerate(notes):
        one = bell(note)
        start = int(at * 0.085 * RATE)
        wave[start : start + len(one)] += one
    return wave


def pop(note: float) -> np.ndarray:
    t = moment(0.13)
    return (
        np.sin(2 * np.pi * (pitch(note) * t + 900 * t**2))
        * np.exp(-36 * t)
        * np.minimum(1, t * 900)
    )


def click() -> np.ndarray:
    t = moment(0.05)
    noise = np.random.default_rng(1).normal(0, 1, len(t)) * np.exp(-t * 420)
    return noise * 0.6 + np.sin(2 * np.pi * 1900 * t) * np.exp(-t * 180) * 0.5


def thud() -> np.ndarray:
    return drum(120, 41, 0.75, 22) * 1.1


def whoosh(seconds: float, way: int = 1) -> np.ndarray:
    count = int(seconds * RATE)
    noise = np.random.default_rng(3).normal(0, 1, count)
    low = np.convolve(noise, np.ones(70) / 70, "same")
    high = np.convolve(noise, np.ones(8) / 8, "same")
    k = np.linspace(0, 1, count)
    wave = (high * k + low * 3 * (1 - k) - low) * np.sin(np.pi * k) ** 2
    pan = k if way < 0 else 1 - k
    return np.stack([wave * np.sqrt(1 - pan), wave * np.sqrt(pan)], 1)


def ringing(seconds: float) -> np.ndarray:
    """An old telephone: two bells and the hammer between them."""
    t = moment(seconds)
    beat = np.sin(2 * np.pi * 21 * t) > 0
    wave = np.where(beat, np.sin(2 * np.pi * 1210 * t), np.sin(2 * np.pi * 1490 * t))
    wave += 0.4 * np.where(beat, np.sin(2 * np.pi * 2650 * t), np.sin(2 * np.pi * 3300 * t))
    gate = ((t % 1.25) < 0.8).astype(float)
    gate = np.convolve(gate, np.ones(900) / 900, "same")
    return wave * gate * np.minimum(1, (seconds - t) * 12) * 0.5


def room(track: np.ndarray, seconds: float = 1.9) -> np.ndarray:
    """What a good room gives back."""
    t = moment(seconds)
    sides = []
    size = 2 ** int(np.ceil(np.log2(len(track) + len(t))))
    for side in range(2):
        noise = np.random.default_rng(70 + side).normal(0, 1, len(t))
        noise = np.convolve(noise, np.ones(9) / 9, "same") * np.exp(-t * 6.5 / seconds)
        noise[: int(0.012 * RATE)] = 0
        noise /= np.sqrt((noise**2).sum())
        back = np.fft.irfft(np.fft.rfft(track[:, side], size) * np.fft.rfft(noise, size), size)
        sides.append(back[: len(track)])
    return np.stack(sides, 1)


def wide(wave: np.ndarray, pan: float = 0) -> np.ndarray:
    """`pan` is from -1 for left to 1 for right."""
    if wave.ndim == 2:
        return wave
    angle = (pan + 1) * np.pi / 4
    return np.stack([wave * np.cos(angle), wave * np.sin(angle)], 1) * 1.2


def music(seconds: float, parts: list[tuple[float, str]]) -> np.ndarray:
    """`parts` are where each kind of music begins: "alone", "band", "close", "soft", "still" or
    "full". Every part starts on a first beat of its own."""
    dry = np.zeros((int((seconds + 4) * RATE), 2))
    wet = np.zeros_like(dry)

    def add(when: float, wave: np.ndarray, loud: float, pan: float = 0, far: float = 0.25) -> None:
        start = int(when * RATE)
        if 0 <= start < len(dry):
            wave = wide(wave, pan)[: len(dry) - start] * loud
            dry[start : start + len(wave)] += wave
            wet[start : start + len(wave)] += wave * far

    made: dict = {}

    def once(kind, *what):
        if (kind, what) not in made:
            made[kind, what] = kind(*what)
        return made[kind, what]

    kick, low, tap = drum(170, 48, 0.3), drum(210, 88, 0.34), drum(420, 260, 0.14)
    shake, hat, hands = hiss(0.07, 6, 5), hiss(0.03, 7, 6), clap()
    for at, (start, kind) in enumerate(parts):
        stop = parts[at + 1][0] if at + 1 < len(parts) else seconds + 1
        step = 0
        while (when := start + step * BEAT / 2) < stop - 0.06:
            bar, place = step // 8, step % 8
            deep, chord = CHORDS[bar % 8]
            tune = MELODY[step % 64]
            left = stop - when
            if kind in ("alone", "still"):
                if place in (0, 3, 6):
                    note = chord[(place // 3 + bar) % 4] - (3 if kind == "alone" and bar % 2 else 0)
                    add(when, once(piano, note, 3.0, 0.3), 0.3, -0.25 + 0.2 * place / 3, 0.7)
                if place == 0:
                    add(when, once(piano, deep + 12, 3.2, 0.2), 0.3, -0.3, 0.6)
                    add(
                        when,
                        once(pad, chord[:3], min(8 * BEAT / 2 + 0.7, left + 0.6)),
                        0.12,
                        0,
                        0.6,
                    )
            else:
                full, close = kind == "full", kind == "close"
                if place == 0:
                    length = min(8 * BEAT / 2 + 0.7, left + 0.5)
                    if length > 1.5:
                        add(when, once(pad, chord, length), 0.2 if full else 0.15, 0, 0.6)
                if place in (0, 3, 4, 7) and not close:
                    add(
                        when,
                        once(bass, deep, 0.5 if place in (0, 4) else 0.26),
                        0.36 if place in (0, 4) else 0.24,
                        0,
                        0.03,
                    )
                elif close and place == 0:
                    add(when, once(bass, deep, 1.4), 0.26, 0, 0.05)
                roll = [0, 2, 1, 3, 2, 1, 3, 2][place]
                add(
                    when,
                    once(piano, chord[roll], 1.6, 0.5),
                    0.17 if place % 2 else 0.22,
                    -0.35,
                    0.35,
                )
                if not close and place in (2, 5, 7):
                    for late, note in enumerate(chord[1:]):
                        add(when + late * 0.011, once(pluck, note + 12, 0.7), 0.07, 0.45, 0.3)
                if tune and kind in ("band", "full"):
                    add(
                        when,
                        once(piano, tune + (12 if full and bar % 4 > 1 else 0), 2.2, 0.75),
                        0.3,
                        0.15,
                        0.55,
                    )
                    if full:
                        add(when, once(bell, tune + 12, 1.0), 0.035, 0.4, 0.7)
                if kind in ("band", "full"):
                    if place in (0, 4) or (full and place == 7):
                        add(when, kick, 0.62, 0, 0.03)
                    if place in (3, 6):
                        add(when, low, 0.2, -0.3, 0.12)
                    if place in (1, 5, 7):
                        add(when, tap, 0.13, 0.35, 0.15)
                    if place in (2, 6):
                        add(when, hands, 0.15 if full else 0.1, 0.05, 0.3)
                if kind != "close":
                    add(
                        when + (0.018 if place % 2 else 0),
                        shake,
                        0.1 if place % 2 else 0.06,
                        0.5,
                        0.05,
                    )
                    if full:
                        add(when + BEAT / 4, hat, 0.05, -0.5, 0.03)
                elif place in (0, 4):
                    add(when, low, 0.1, 0, 0.3)
            step += 1
    return (dry + 0.75 * room(wet))[: int(seconds * RATE)]
