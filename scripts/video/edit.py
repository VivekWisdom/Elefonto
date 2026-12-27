"""Cuts the "How it works" video from what record.py filmed and narrate.py spoke.

It draws every frame in a browser, on the landing page's own fonts, so the web app must be
running. `--at 12.5` draws only that moment, and `--sound` makes only the sound.

    uv run --project backend --with playwright scripts/video/edit.py <folder>
"""

import argparse
import asyncio
import json
import subprocess
from bisect import bisect_right
from pathlib import Path

import numpy as np
from playwright.async_api import async_playwright
from script import (
    BUSY,
    BUSY_WORDS,
    DIRECT,
    DIRECT_WORDS,
    GREETINGS,
    JOIN,
    JOIN_WORDS,
    LEFT_AT,
    NAME,
    NARRATION,
    REMIND,
    SMALL,
    WEEK,
)
from tune import bell, music, pop, ringing, whoosh

SITE = "http://localhost:3000"
REPO = Path(__file__).parents[2]
OUT = REPO / "web/public"
FPS, RATE, BROWSERS = 30, 48000, 8
SWEEP = 0.55  # how long the string takes to sweep one scene away
LEAD = 0.45  # and when the narrator then begins
TAP_SECONDS = 0.6
EMPTY = 12_000  # bytes in a picture with nothing on it
SHOWN = {"you": "Rohan", "her": "Mammi", "ai": f"{NAME}, an AI"}


def sound(path: Path) -> np.ndarray:
    command = ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(RATE)]
    command += ["-f", "f32le", "-"]
    made = subprocess.run(command, capture_output=True, check=True).stdout
    return np.frombuffer(made, np.float32)


def level(wave: np.ndarray) -> float:
    return float(np.sqrt(np.mean(wave[np.abs(wave) > 0.02] ** 2)))


class Heard:
    """The sound of a call, and how far a mouth is open at each moment of it."""

    def __init__(self, path: Path) -> None:
        self.wave = sound(path)
        step = RATE // 30
        parts = self.wave[: len(self.wave) // step * step].reshape(-1, step)
        loud = np.sqrt((parts**2).mean(1)) / (level(self.wave) * 1.5)
        self.open = np.clip(np.convolve(loud, [0.25, 0.5, 0.25], "same"), 0, 1)

    def mouth(self, when: float) -> float:
        at = int(when * 30)
        return round(float(self.open[at]), 2) if 0 <= at < len(self.open) else 0


class Film:
    """One phone's pictures, by the time on the call's clock."""

    def __init__(self, folder: Path, name: str, zero: float) -> None:
        notes = json.loads((folder / name / "notes.json").read_text())
        self.name = name
        self.frames = [when - zero for when in notes["frames"]]
        # Before the page opened there was only an empty window.
        self.first = next(
            n
            for n in range(len(self.frames))
            if (folder / name / f"{n:05}.jpg").stat().st_size > EMPTY
        )
        self.taps = [
            (when - zero, *map(float, what.split()[1:]))
            for when, what in notes["events"]
            if what.startswith("tap")
        ]
        self.marks = {what: when - zero for when, what in notes["events"]}

    def at(self, when: float) -> dict:
        frame = max(self.first, bisect_right(self.frames, when) - 1)
        shot = {"src": f"shots/{self.name}/{frame:05}.jpg"}
        for tapped, x, y in self.taps:
            if 0 <= when - tapped < TAP_SECONDS:
                shot["tap"] = [x, y, (when - tapped) / TAP_SECONDS]
        return shot


class Edit:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.scenes: list[tuple[float, float, callable]] = []
        self.now = 0.0
        self.said: list[tuple[float, np.ndarray]] = []
        self.effects: list[tuple[float, np.ndarray, float]] = []
        self.cues: list[tuple[float, float, str]] = []
        self.quiet: list[tuple[float, float]] = []  # where people are talking to each other
        self.voices = {name: sound(folder / f"say-{name}.wav") for name in NARRATION}
        self.poster = 0.0

    # --- the narrator

    def sentences(self, name: str) -> list[tuple[float, str]]:
        """When each sentence begins, from the pauses between them."""
        parts = NARRATION[name].replace("? ", "?|").replace(". ", ".|").replace("! ", "!|")
        parts = parts.split("|")
        wave = self.voices[name]
        step = RATE // 100
        loud = np.sqrt((wave[: len(wave) // step * step].reshape(-1, step) ** 2).mean(1))
        pauses, since = [], None
        for at, still in enumerate([*(loud < 0.012), False]):
            if still and since is None:
                since = at
            elif not still and since is not None:
                pauses.append((at / 100, (at - since) / 100))
                since = None
        whole, spoken, begins = sum(map(len, parts)), 0, [pauses[0][0] if pauses else 0.0]
        for part in parts[:-1]:
            spoken += len(part)
            guess = len(wave) / RATE * spoken / whole
            begins.append(max(pauses, key=lambda one: one[1] - 0.6 * abs(one[0] - guess))[0])
        return list(zip(sorted(begins), parts, strict=True))

    def narrate(self, name: str, after: float = LEAD) -> tuple[float, list[float]]:
        """Speak it this long into the coming scene: when it ends, and when each sentence begins."""
        wave = self.voices[name]
        self.said.append((self.now + after, wave))
        ends = after + len(wave) / RATE
        found = self.sentences(name)
        stops = [begins for begins, _ in found[1:]] + [len(wave) / RATE]
        for (begins, text), stop in zip(found, stops, strict=True):
            self.cues.append((self.now + after + begins, self.now + after + stop - 0.03, text))
        return ends, [after + begins for begins, _ in found]

    def effect(self, after: float, wave: np.ndarray, loud: float) -> None:
        self.effects.append((self.now + after, wave, loud))

    def scene(self, seconds: float, draw, sweeps: bool = True) -> None:
        if sweeps and self.now:
            self.effect(0, whoosh(SWEEP + 0.1), 0.22)
        self.scenes.append((self.now, self.now + seconds, draw, sweeps and self.now > 0))
        self.now += seconds

    # --- the scenes

    def build(self) -> None:
        ends, [first, second] = self.narrate("week", 0.6)
        each = (ends + 0.35) / len(WEEK)
        week = {
            "scene": "week",
            "days": [[day, at * each] for at, day in enumerate(WEEK)],
            "thoughts": WEEK,
            "band": [
                [first, "You always mean to call."],
                [second, "Then a busy week gets in the way."],
            ],
        }
        self.scene(ends + 0.35, lambda t: week | {"t": t})

        ends, _ = self.narrate("hello", 0.5)
        hello = {"scene": "hello", "band": [[1.3, "Call the ones you miss."]]}
        for at in range(8):
            self.effect(0.12 + at * 0.07, pop(520 + at * 60), 0.1)
        self.scene(ends + 0.7, lambda t: hello | {"t": t})

        self.build_direct()
        self.build_join()
        self.build_busy()
        self.build_recap()
        self.build_tell()
        self.build_family()
        self.build_more()

    def phones(self, kind: str, scene: str, words):
        """What a call looks like at a moment on its own clock."""
        me, them = self.films[f"{kind}-me"], self.films[f"{kind}-them"]
        heard = self.heard[kind]

        def picture(when: float, voices: bool = True) -> dict:
            line = next((one for one in words if voices and one[0] <= when < one[1]), None)
            talk = {"you": 0, "her": 0, "ai": 0}
            now = {"scene": scene, "me": me.at(when), "them": them.at(when), "talk": talk}
            if line:
                talk[line[2]] = heard.mouth(when)
                now["line"] = line
            return now

        return picture

    def told(self, kind: str, scene: str, words, parts, extra) -> None:
        """The parts of a call in which people speak, with their real sound."""
        picture = self.phones(kind, scene, words)
        heard = self.heard[kind].wave
        begins = self.now
        place = {"you": 0.04, "ai": 0.5, "her": 0.96}

        def camera(starts: float, when: float) -> list[float]:
            """Where it looks, a little ahead of whoever speaks next, and how near it is."""
            looks = []
            for back in np.linspace(0, 1, 25):
                then = max(starts, when + 0.7 - back)
                spoke = [one[2] for one in words if one[0] <= then]
                looks.append(place[spoke[-1]] if spoke else 0.5)
            return [float(np.mean(looks)), 1.1]

        for starts, ends in parts:
            piece = heard[int(starts * RATE) : int(ends * RATE)].copy()
            fade = int(0.04 * RATE)
            piece[:fade] *= np.linspace(0, 1, fade)
            piece[-fade:] *= np.linspace(1, 0, fade)
            self.said.append((self.now, piece))

            def draw(t: float, starts=starts) -> dict:
                when = starts + t
                now = picture(when)
                now["camera"] = camera(starts, when)
                if line := now.pop("line", None):
                    since = max(line[0], starts) - starts
                    now["said"] = [line[2], line[3], since]
                    now["band"] = [[since, line[4], SHOWN[line[2]], 0.05]]
                return now | extra(when) | {"t": t}

            self.scene(ends - starts, draw, sweeps=False)
        self.quiet.append((begins, self.now))

    def build_direct(self) -> None:
        ends, begins = self.narrate("direct")
        shows = ["If they join too, just ring them.", "No AI in the call.", "Only the two of you."]
        band = [list(one) for one in zip(begins, shows, strict=True)]
        picture = self.phones("direct", "direct", DIRECT_WORDS)
        starts, rings = DIRECT[0][0], self.films["direct-them"].marks["rings"]
        (_, first), (again, last), talk = DIRECT
        seconds = ends + 0.7
        told = [0, seconds * 0.68, seconds * 0.7, seconds]
        clock = [starts, first, again, last]

        def draw(t: float) -> dict:
            when = float(np.interp(t, told, clock))
            now = picture(when, voices=False)
            now |= {"ringing": rings <= when < -1.6, "waiting": when < rings}
            return now | {"t": t, "band": band}

        rung = float(np.interp(rings, clock, told))
        self.effect(rung, ringing(float(np.interp(-1.6, clock, told)) - rung), 0.16)
        self.scene(seconds, draw)
        self.told(
            "direct",
            "direct",
            DIRECT_WORDS,
            [talk],
            lambda when: {"linked": when + 0.1, "atEar": True, "love": True},
        )

    def build_join(self) -> None:
        ends, begins = self.narrate("link")
        shows = ["No app? Send a link.", None, "They tap it, and an AI says hello for you."]
        shows = [text for text in shows if text]
        band = [[begins[0], shows[0]], [begins[-1], shows[1]]]
        picture = self.phones("join", "join", JOIN_WORDS)
        seconds, (starts, stops) = ends + 0.35, JOIN[0]

        def draw(t: float) -> dict:
            when = float(np.interp(t, [0, 2.3, seconds], [starts, -5.2, stops]))
            now = picture(when, voices=False) | {"ai": True, "rise": 0, "waiting": t < 2.2}
            return now | {"t": t, "band": band, "sent": max(0, (t - 1.1) / 1.1)}

        self.effect(1.1, whoosh(0.7), 0.15)
        self.effect(2.2, bell(880), 0.12)
        self.scene(seconds, draw)
        there = {"ai": True, "herEar": True}
        self.told("join", "join", JOIN_WORDS, JOIN[1:5], lambda at: there | {"rise": at - 0.7})

        left, _ = self.narrate("alone", 0.35)
        starts, stops = JOIN[4][1], JOIN[5][0]

        def leaves(t: float) -> dict:
            when = float(np.interp(t, [0, 0.9, left + 0.2], [starts, LEFT_AT, stops]))
            now = picture(when, voices=False) | there | {"rise": 9, "love": True, "atEar": True}
            band = [[0.35, "It’s just the two of them."]]
            return now | {"t": t, "alone": t - 0.3, "band": band}

        self.effect(0.55, bell(660), 0.12)
        self.poster = self.now + left
        self.scene(left + 0.2, leaves, sweeps=False)
        self.told(
            "join",
            "join",
            JOIN_WORDS,
            JOIN[5:],
            lambda _: there | {"rise": 9, "alone": 9, "love": True, "atEar": True},
        )

    def build_busy(self) -> None:
        ends, begins = self.narrate("cannot")
        band = [[begins[0], "And when Rohan can’t talk?"], [begins[1], "The AI keeps her company."]]
        picture = self.phones("busy", "busy", BUSY_WORDS)
        seconds, (starts, stops) = ends + 0.3, BUSY[0]
        there = {"ai": True, "rise": 9, "busy": True, "herEar": True}

        def draw(t: float) -> dict:
            when = float(np.interp(t, [0, seconds], [starts, stops]))
            return picture(when, voices=False) | there | {"t": t, "band": band}

        self.scene(seconds, draw)
        self.told("busy", "busy", BUSY_WORDS, BUSY[1:], lambda _: there)

    def build_recap(self) -> None:
        ends, begins = self.narrate("recap")
        film = self.films["busy-me"]
        said = begins[-1]
        each = (ends - said) / 3.3
        cards = [
            [said, "Mood, from her words", "Bright"],
            [said + each, "She shared", "Made carrot halwa"],
            [said + 2 * each, "Next time", "Ask how the halwa turned out"],
        ]
        for at, *_ in cards:
            self.effect(at, pop(640), 0.16)
        recap = {"scene": "recap", "cards": cards, "shot": film.at(film.frames[-1])}
        recap["band"] = [[begins[0], "Then Rohan gets a recap."]]
        self.scene(ends + 0.8, lambda t: recap | {"t": t})

        ends, begins = self.narrate("secret")
        secret = {"scene": "secret", "hideAt": begins[-1] - 0.2}
        secret["band"] = [
            [begins[0], "And the sweater?"],
            [begins[-1], "An elephant can keep a secret."],
        ]
        self.effect(begins[-1], bell(523), 0.14)
        self.scene(ends + 0.7, lambda t: secret | {"t": t})

    def build_tell(self) -> None:
        film, heard = self.films["tell"], self.heard["tell"]
        marks = film.marks
        starts, stops = max(0, marks["say remind"]), marks["said remind"]
        ends, begins = self.narrate("tell")
        speaks, spoken = ends + 0.25, ends + 0.25 + stops - starts
        piece = heard.wave[int(starts * RATE) : int(stops * RATE)]
        self.said.append((self.now + speaks, piece))
        saves = spoken + 1.7
        self.effect(saves, bell(784), 0.16)
        told, _ = self.narrate("told", saves + 0.35)
        clock = [marks["What shall I do?"] + 0.25, starts, stops, marks["Remind me"] + 0.3]
        clock += [marks["Remind me"] + 2.6, film.frames[-1]]
        times = [0, speaks, spoken, spoken + 0.5, saves, saves + 0.8]
        band = [[begins[0], "Too busy to type?"], [begins[-1], "Just tell the elephant."]]
        band += [[speaks, REMIND, "Rohan", 0.18], [saves + 0.35, "Done. It’s in the calendar."]]

        def draw(t: float) -> dict:
            when = float(np.interp(t, times, clock))
            talk = {"you": heard.mouth(when) if speaks < t < spoken else 0}
            now = {"scene": "tell", "t": t, "shot": film.at(when), "talk": talk, "band": band}
            if speaks <= t < saves:
                now["said"] = ["you", f"“{REMIND}”", speaks]
            return now | {"doneAt": saves}

        self.scene(told + 0.7, draw)

    def build_family(self) -> None:
        film = self.films["week"]
        ends, begins = self.narrate("family")
        band = [[begins[0], "Bring the whole family."]]
        band += [[begins[-1], "It plans who calls whom this week."]]
        # What the phone shows, and from when. Between them it was loading.
        shows = [(0, film.marks["Our family"] + 1.2), (begins[-1], film.marks["plan"] + 0.4)]
        shows += [(begins[-1] + 1.3, film.marks["calendar"] + 0.01), (ends + 0.1, film.frames[-1])]

        def draw(t: float) -> dict:
            when = next(when for at, when in reversed(shows) if t >= at)
            return {"scene": "family", "t": t, "shot": film.at(when), "band": band}

        for at in range(5):
            self.effect(0.15 + at * 0.16, pop(440 + 80 * at), 0.12)
        self.scene(ends + 1.5, draw)

    def build_more(self) -> None:
        ends, begins = self.narrate("languages")
        many = {"scene": "languages", "greetings": GREETINGS}
        many["band"] = [[begins[0], "It speaks eleven languages."]]
        for at in range(len(GREETINGS)):
            self.effect(0.15 + at * 0.13, pop(500 + 45 * at), 0.1)
        self.scene(max(ends + 0.6, 2.9), lambda t: many | {"t": t})

        ends, begins = self.narrate("translate")
        two = {"scene": "translate", "band": [[begins[0], "It can translate your call."]]}
        self.effect(1.5, pop(700), 0.14)
        self.scene(ends + 0.6, lambda t: two | {"t": t})

        ends, begins = self.narrate("trust")
        trust = {"scene": "trust", "at": begins}
        trust["cards"] = ["“I’m an AI.”", "“Stop” means stop", "Delete it all"]
        trust["band"] = [
            [begins[0], "It always says it’s an AI."],
            [begins[1], "Say stop, and the calls stop."],
            [begins[2], "Delete everything, any time."],
        ]
        for at in begins:
            self.effect(at, pop(360), 0.18)
        self.scene(ends + 0.6, lambda t: trust | {"t": t})

        ends, begins = self.narrate("setup")
        film = self.films["setup"]
        steps = [
            [begins[1], "Your name"],
            [begins[2], "Your voice, or an AI voice"],
            [begins[3], "The people you miss"],
        ]
        marks = film.marks
        titles = ["What do they call you?", "Open calls in your own voice", "Add someone"]
        shows = [0, *(at - 0.15 for at in begins[1:]), ends + 0.7]
        clock = [marks[titles[0]] + 0.2, marks[titles[0]] + 0.5, marks[titles[1]] + 0.3]
        clock += [marks[titles[2]] + 0.2, marks["Send the invitations"] + 1.5]
        held = marks[titles[0]] + 1.3, marks[titles[1]] + 1.2
        for at, _ in steps:
            self.effect(at, pop(560), 0.16)

        def quick(t: float) -> dict:
            step = max(0, bisect_right(shows, t) - 1)
            when = float(np.interp(t, shows, clock))
            if step in (1, 2):  # stay on this step until the next is said
                part = (t - shows[step]) / (shows[step + 1] - shows[step])
                when = clock[step] + part * (held[step - 1] - clock[step])
            now = {"scene": "setup", "t": t, "steps": steps, "shot": film.at(when)}
            return now | {"band": [[begins[0], "Setting up is quick."]]}

        self.scene(ends + 0.7, quick)

        ends, begins = self.narrate("end", 0.6)
        looks = ["direct", "join", "busy", "family", "translate"]
        pictures = []
        for one in looks:
            starts, stops, draw, _ = [
                scene for scene in self.scenes if scene[2](0)["scene"] == one
            ][-1]
            picture = draw((stops - starts) * 0.55)
            pictures.append(picture)
        end = {"scene": "end", "pictures": pictures, "small": SMALL}
        end["band"] = [[begins[-1], "Call the ones you miss."]]
        self.scene(ends + 2.6, lambda t: end | {"t": t})

    # --- sound

    def mix(self) -> Path:
        track = np.zeros(int((self.now + 0.1) * RATE), np.float32)

        def add(when: float, wave: np.ndarray, loud: float) -> None:
            start = int(when * RATE)
            wave = wave[: len(track) - start]
            track[start : start + len(wave)] += wave * loud

        for when, wave in self.said:
            add(when, wave, 0.13 / level(wave))
        # The music steps back while someone speaks, and further while people talk to each other.
        step = RATE // 50
        whole = len(track) // step
        loud = np.sqrt((track[: whole * step].reshape(-1, step) ** 2).mean(1)) > 0.01
        speech = np.convolve(loud, np.ones(25) / 25, "same")
        calls = np.zeros(whole)
        for starts, ends in self.quiet:
            calls[int(starts * 50) : int(ends * 50)] = 1
        calls = np.convolve(calls, np.ones(40) / 40, "same")
        gain = (1 - 0.55 * np.clip(speech * 1.6, 0, 1)) * (1 - 0.62 * calls)
        gain[-75:] *= np.linspace(1, 0, 75)
        begins = self.scenes[1][0]  # until the name appears, only a few notes
        tune = music(len(track) / RATE, begins, self.scenes[-1][0], RATE)[: len(track)]
        smooth = np.interp(np.arange(len(track)) / step, np.arange(whole), gain)
        for when, wave, much in self.effects:
            add(when, wave, much)
        path = self.folder / "mix.f32"
        (track + tune * smooth * 0.5).astype(np.float32).tofile(path)
        return path

    def captions(self) -> str:
        """Only what the narrator says. The words of the calls are in the picture, in its lower
        part, so these are shown at the top."""

        def clock(t: float) -> str:
            return f"00:{int(t // 60):02}:{t % 60:06.3f}"

        cues = [f"{clock(a)} --> {clock(b)} line:4%\n{text}" for a, b, text in self.cues]
        return "WEBVTT\n\n" + "\n\n".join(cues).replace("'", "’") + "\n"

    # --- pictures

    def at(self, when: float) -> dict:
        place = next(n for n, one in enumerate(self.scenes) if when < one[1])
        starts, _, draw, sweeps = self.scenes[place]
        now = draw(when - starts)
        if sweeps and when - starts < SWEEP:
            before = self.scenes[place - 1]
            now["before"] = before[2](when - before[0])
            now["sweep"] = (when - starts) / SWEEP
        return now

    def load(self) -> None:
        shots = self.folder / "shots"
        self.films, self.heard = {}, {}

        def zero(name: str, what: str = "sound") -> float:
            found = json.loads((shots / name / "notes.json").read_text())[what]
            return found[0] if isinstance(found, list) else found

        for kind in ("join", "busy", "direct"):
            for side in ("me", "them"):
                name = f"{kind}-{side}"
                self.films[name] = Film(shots, name, zero(f"{kind}-them"))
            self.heard[kind] = Heard(shots / f"{kind}-them" / "sound.webm")
        self.films["tell"] = Film(shots, "tell", zero("tell"))
        self.heard["tell"] = Heard(shots / "tell" / "sound.webm")
        for name in ("setup", "week"):
            self.films[name] = Film(shots, name, zero(name, "frames"))


# Node takes the types out of the app's own drawing of the elephant, so that the video uses it.
PLAIN = "const m=require('module');process.stdout.write(m.stripTypeScriptTypes(require('fs').readFileSync(process.argv[1],'utf8')))"


async def draw(edit: Edit, moments: list[float], names: list[Path]) -> None:
    async def serve(route) -> None:
        path = route.request.url.split("/film/")[1]
        if path.startswith("web/"):
            command = ["node", "-e", PLAIN, REPO / path]
            made = await asyncio.to_thread(subprocess.run, command, capture_output=True, check=True)
            await route.fulfill(body=made.stdout, content_type="text/javascript")
        else:
            await route.fulfill(path=edit.folder / path)

    async with async_playwright() as play:

        async def work(first: int) -> None:
            browser = await play.chromium.launch(channel="chrome")
            page = await browser.new_page(viewport={"width": 1920, "height": 1080})
            page.on("pageerror", lambda error: print("page:", str(error)[:300]))
            await page.route("**/*.js*", lambda route: route.abort())
            await page.route("**/film/**", serve)
            await page.goto(f"{SITE}/welcome")
            await page.add_script_tag(content=(Path(__file__).parent / "stage.js").read_text())
            await page.wait_for_function("window.ready")
            await page.evaluate(
                "async () => { for (const f of document.fonts) if (/baloo|mukta/i.test(f.family)) "
                "await f.load().catch(() => 0) }"
            )
            for at in range(first, len(moments), BROWSERS):
                await page.evaluate("(now) => window.draw(now)", edit.at(moments[at]))
                await page.screenshot(path=names[at], type="jpeg", quality=95)
            await browser.close()

        await asyncio.gather(*(work(first) for first in range(min(BROWSERS, len(moments)))))


def main() -> None:
    parser = argparse.ArgumentParser(description="Cut the video")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--at", type=float, nargs="+", help="draw only these moments")
    parser.add_argument("--sound", action="store_true", help="only the sound, with new pictures")
    args = parser.parse_args()
    folder = args.folder.resolve()
    edit = Edit(folder)
    edit.load()
    edit.build()
    starts = (f"{draw(0)['scene']} {start:.1f}" for start, _, draw, _ in edit.scenes)
    print(f"{edit.now:.1f} s:", ", ".join(starts))
    if args.at:
        names = [folder / f"at-{when:05.1f}.jpg" for when in args.at]
        asyncio.run(draw(edit, args.at, names))
        return
    drawn = folder / "drawn"
    drawn.mkdir(exist_ok=True)
    if not args.sound:
        for old in drawn.glob("*.jpg"):
            old.unlink()
        count = int(edit.now * FPS)
        moments = [n / FPS for n in range(count)]
        asyncio.run(draw(edit, moments, [drawn / f"{n:05}.jpg" for n in range(count)]))
    (OUT / "how-it-works.vtt").write_text(edit.captions())
    command = ["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", drawn / "%05d.jpg"]
    command += ["-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", edit.mix()]
    command += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", str(RATE)]
    command += ["-c:v", "libx264", "-preset", "slow", "-crf", "31", "-tune", "animation"]
    command += ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "112k", "-ac", "1", "-shortest"]
    command += ["-map_metadata", "-1", "-movflags", "+faststart", OUT / "how-it-works.mp4"]
    subprocess.run(command, check=True)
    poster = ["ffmpeg", "-v", "error", "-y", "-i", drawn / f"{int(edit.poster * FPS):05}.jpg"]
    poster += ["-vf", "scale=1280:-1", "-q:v", "4", OUT / "how-it-works.jpg"]
    subprocess.run(poster, check=True)


if __name__ == "__main__":
    main()
