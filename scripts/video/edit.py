"""Cuts the film from what record.py filmed and narrate.py spoke.

It draws every frame in a browser, on the landing page's own fonts, so the web app must be
running. `--at 12.5` draws only that moment, and `--sound` makes only the sound again.

    uv run --project backend --with playwright scripts/video/edit.py <folder>
"""

import argparse
import asyncio
import json
import os
import subprocess
from bisect import bisect_right
from pathlib import Path

import numpy as np
from playwright.async_api import async_playwright
from script import BUSY, ELEPHANT, JOIN, NARRATION, NUMBER, SMALL
from tune import bell, chime, click, music, pop, ringing, thud, whoosh, wide

SITE = os.environ.get("FILM_SITE", "http://localhost:3000")
REPO = Path(__file__).parents[2]
FPS, RATE, BROWSERS = 30, 48000, 8
SWEEP = 0.5  # how long one scene takes to follow another
TAP = 0.6
LOUD = 0.12
EMPTY = 12_000  # bytes in a picture with nothing on it
LANGUAGES = ["hi", "ta", "bn", "te", "mr", "gu", "kn", "ml", "pa", "od", "en"]


def sound(path: Path, quicker: float = 1) -> np.ndarray:
    command = ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(RATE)]
    command += ["-af", f"atempo={quicker}"] if quicker != 1 else []
    made = subprocess.run([*command, "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(made, np.float32)


def level(wave: np.ndarray) -> float:
    return float(np.sqrt(np.mean(wave[np.abs(wave) > 0.02] ** 2)))


def tight(wave: np.ndarray, longest: float = 0.26) -> np.ndarray:
    """Without the silence around it, and with no pause longer than this."""
    step = RATE // 100
    loud = np.sqrt((wave[: len(wave) // step * step].reshape(-1, step) ** 2).mean(1)) > 0.01
    on = np.flatnonzero(loud)
    kept, still = [], 0
    for at in range(max(0, on[0] - 3), min(len(loud), on[-1] + 9)):
        still = 0 if loud[at] else still + 1
        if still * 0.01 <= longest:
            kept.append(wave[at * step : (at + 1) * step])
    whole = np.concatenate(kept).copy()
    fade = int(0.012 * RATE)
    whole[:fade] *= np.linspace(0, 1, fade)
    whole[-fade * 4 :] *= np.linspace(1, 0, fade * 4)
    return whole


class Film:
    """One phone's pictures, by the time since the first."""

    def __init__(self, shots: Path, name: str) -> None:
        notes = json.loads((shots / name / "notes.json").read_text())
        self.name, zero = name, notes["frames"][0]
        self.frames = [when - zero for when in notes["frames"]]
        files = (shots / name / f"{at:05}.jpg" for at in range(len(self.frames)))
        self.first = next(at for at, file in enumerate(files) if file.stat().st_size > EMPTY)
        events = [(when - zero, what) for when, what in notes["events"]]
        self.taps = [(w, *map(float, x.split()[1:])) for w, x in events if x.startswith("tap")]
        self.marks = {what: when for when, what in events}

    def at(self, when: float) -> dict:
        frame = max(self.first, bisect_right(self.frames, when) - 1)
        shot = {"src": f"shots/{self.name}/{frame:05}.jpg"}
        for tapped, x, y in self.taps:
            if 0 <= when - tapped < TAP:
                shot["tap"] = [x, y, (when - tapped) / TAP]
        return shot


class Edit:
    def __init__(self, folder: Path, number: str) -> None:
        self.folder, self.number = folder, number
        shots = folder / "shots"
        names = ("setup", "elephant", "join-me", "join-them", "busy-me")
        self.films = {name: Film(shots, name) for name in names}
        self.voices = {
            one.stem: tight(sound(one, 1.07 if one.stem in NARRATION else 1))
            for one in sorted((folder / "voices").glob("*.wav"))
        }
        self.calls = {
            name: sound(shots / name / "sound.webm")
            for name in ("elephant", "join-them", "busy-them")
        }
        self.now = 0.0
        self.scenes: list[tuple] = []
        self.said: list[tuple[float, np.ndarray, float]] = []
        self.effects: list[tuple[float, np.ndarray, float, float]] = []
        self.cues: list[tuple[float, float, str]] = []
        self.parts: list[tuple[float, str]] = []

    # --- what is heard. Every time here is from the beginning of the coming scene.

    def tell(self, name: str, after: float) -> float:
        """The narrator says it from then on. When it ends."""
        wave = self.voices[name]
        ends = after + len(wave) / RATE
        self.said.append((self.now + after, wave, 1.0))
        self.cues.append((self.now + after, self.now + ends + 0.1, NARRATION[name]))
        return ends

    def effect(self, after: float, wave: np.ndarray, loud: float, pan: float = 0) -> None:
        self.effects.append((self.now + after, wave, loud, pan))

    def lines(self, script: dict, call: str, after: float, gap: float = 0.16, gaps=None) -> dict:
        """People and the AI, one after the other: when each begins and ends, and how open the mouth
        is."""
        found = {}
        for name, (who, words, means, clips, clock) in script.items():
            pieces = [
                self.voices[one]
                if isinstance(one, str)
                else tight(self.calls[call][int(one[0] * RATE) : int(one[1] * RATE)])
                for one in clips
            ]
            silence = np.zeros(int(0.12 * RATE), np.float32)
            wave = np.concatenate([p for one in pieces for p in (one, silence)][:-1])
            after += (gaps or {}).get(name, gap)
            ends = after + len(wave) / RATE
            self.said.append((self.now + after, wave, 1.06 if who != "AI" else 1.0))
            step = RATE // FPS
            loud = np.sqrt((wave[: len(wave) // step * step].reshape(-1, step) ** 2).mean(1))
            mouth = np.clip(
                np.convolve(loud / (level(wave) * 1.5), [0.25, 0.5, 0.25], "same"), 0, 1
            )
            found[name] = (after, ends, who, words, means, clock, mouth)
            after = ends
        return found

    @staticmethod
    def speaking(found: dict, t: float, hold: float = 0.12) -> dict:
        talk, said = {"Rohan": 0, "Mammi": 0, "AI": 0}, None
        for starts, ends, who, words, means, _, mouth in found.values():
            if starts <= t < ends + hold:
                at = int((t - starts) * FPS)
                talk[who] = round(float(mouth[at]), 2) if at < len(mouth) else 0
                said = [who, words, means, starts]
        return {"talk": talk, "said": said}

    @staticmethod
    def clock(found: dict, before: list, after: list):
        """From the time of the scene to the time on the phone, which has longer waits."""
        points = [*before]
        for starts, ends, *_, (first, last), _ in found.values():
            points += [(starts, first), (ends, last)]
        points += after
        times, there = zip(*points, strict=True)
        return lambda t: float(np.interp(t, times, there))

    def scene(self, name: str, seconds: float, draw, way: int | str = 1, cues: dict | None = None):
        """`way` is how it follows the one before: a sweep from the right (1), one from the left
        (-1), an "iris", or 0 for a plain cut."""
        if self.now and way:
            self.effect(-0.05, whoosh(SWEEP + 0.25, -1 if way == -1 else 1), 0.2)
        cues = (cues or {}) | {"end": seconds}
        whole = lambda t: {"scene": name, "t": round(t, 4), "c": cues} | draw(t)
        self.scenes.append((self.now, self.now + seconds, whole, way if self.now else 0, name))
        self.now += seconds

    def band(self, kind: str, after: float = 0) -> None:
        self.parts.append((self.now + after, kind))

    # --- the scenes

    def build(self) -> None:
        self.band("alone")
        mean = self.voices["mean"]
        every = 0.35 + 0.55 * len(mean) / RATE  # "Every single day" begins about here
        ends = self.tell("mean", 0.35)
        flips = [0.9 + 1.0 * k - 0.055 * k * k for k in range(7)]
        flips = [one * (ends + 0.2) / flips[-1] for one in flips]
        for at in flips:
            self.effect(at, click(), 0.3, 0.1)
        stops = self.tell("tomorrow", ends + 0.45)
        word = stops - 0.75
        self.effect(word, thud(), 0.55)
        self.scene(
            "tomorrow",
            stops + 0.75,
            lambda t: {},
            0,
            {"mean": 0.35, "every": every, "thinks": 1.0, "flips": flips, "word": word},
        )

        self.band("band")
        ends = self.tell("meet", 0.5)
        for at in range(8):
            self.effect(
                0.1 + at * 0.055, pop(62 + [0, 4, 7, 9, 12, 16, 19, 24][at]), 0.16, -0.6 + at * 0.17
            )
        self.effect(0.75, chime(74, 78, 81), 0.08)
        self.scene("hello", ends + 0.55, lambda t: {}, "iris", {"line": 0.5 + 0.42 * (ends - 0.5)})

        self.setup()
        self.elephant()
        self.join()
        self.busy()
        self.line()
        self.more()

    def setup(self) -> None:
        film = self.films["setup"]
        google = self.tell("google", 0.55)
        press = google + 0.05
        phone = press + 0.45
        adds = self.tell("add", phone + 0.25)
        self.effect(press, click(), 0.6)
        m = film.marks
        seconds = max(adds + 0.7, phone + 4.4)
        added = [phone + one for one in (1.75, 2.75, 3.6)]
        clock = [
            (phone, m["form Mammi"] - 0.1),
            (added[0] - 0.55, m["form Mammi"] + 1.45),
            (added[0], m["added Mammi"] + 0.05),
        ]
        clock += [
            (added[0] + 0.25, m["form Papa"]),
            (added[1] - 0.3, m["form Papa"] + 1.35),
            (added[1], m["added Papa"] + 0.05),
        ]
        clock += [
            (added[1] + 0.2, m["form Nani"]),
            (added[2] - 0.25, m["form Nani"] + 1.35),
            (added[2], film.frames[-1]),
        ]
        times, there = zip(*clock, strict=True)
        for at, note in zip(added, (74, 78, 81), strict=True):
            self.effect(at, pop(note), 0.22, -0.4)

        def draw(t: float) -> dict:
            when = float(np.interp(t, times, there))
            shot = {"src": "shots/setup/people.png"} if t > added[2] else film.at(when)
            return {"home": "shots/home/top.png", "press": [956, 776], "shot": shot}

        self.scene("setup", seconds, draw, 1, {"press": press, "phone": phone, "added": added})

    def elephant(self) -> None:
        film = self.films["elephant"]
        self.band("soft")
        ends = self.tell("tell", 0.35)
        tap = 2.35
        self.effect(tap, click(), 0.6)
        self.effect(tap + 0.25, chime(74, 81), 0.1, 0.4)
        found = self.lines(ELEPHANT, "elephant", ends + 0.05, 0.22)
        leaves = found["yes-call"][1]
        clock = self.clock(
            found,
            [(0, 0.4), (tap, 1.5), (tap + 0.9, 5.6)],
            [(leaves + 0.55, 28.6), (leaves + 0.9, 29.4)],
        )
        done = found["done"][0] + 0.5
        self.effect(done, chime(74, 78, 81), 0.12, 0.5)
        nine = found["nine"][0] + 0.62 * (found["nine"][1] - found["nine"][0])
        self.effect(nine, thud(), 0.3, 0.4)
        cues = {
            "tap": tap,
            "done": done,
            "who": found["who"][0],
            "nine": nine,
            "yes": found["yes-call"][0],
        }
        self.scene(
            "elephant",
            leaves + 0.5,
            lambda t: {"shot": film.at(clock(t))} | self.speaking(found, t),
            1,
            cues,
        )

    def join(self) -> None:
        me, them = self.films["join-me"], self.films["join-them"]
        first = {k: JOIN[k] for k in ("asks", "yes")}
        ends = self.tell("link", 0.3)
        answers = ends + 0.05
        press = answers - 0.55
        self.effect(press, click(), 0.6)
        self.effect(answers, chime(69, 74), 0.1, -0.4)
        found = self.lines(first, "join-them", answers, 0.3)
        stops = found["yes"][1]
        clock = self.clock(
            found, [(0, 0.3), (press, 1.6), (answers + 0.1, 5.5)], [(stops + 0.5, 15.2)]
        )
        self.scene(
            "link",
            stops + 0.25,
            lambda t, found=found: {"shot": them.at(clock(t))} | self.speaking(found, t),
            1,
            {"answers": answers},
        )

        found = self.lines({"brings": JOIN["brings"]}, "join-them", 0.0, 0.1)
        stops = found["brings"][1]
        press = stops - 0.35
        self.effect(0.15, chime(78, 81, 86), 0.1)
        self.effect(press, click(), 0.6)
        times, there = [0, press - 0.05, press + 0.6], [20.25, 22.05, 22.7]
        self.scene(
            "join",
            stops + 0.3,
            lambda t, found=found: (
                {"shot": me.at(float(np.interp(t, times, there)))} | self.speaking(found, t, 0.4)
            ),
            0,
            {"press": press},
        )

        self.band("close")
        found = self.lines({"here": JOIN["here"]}, "join-them", 0.0, 0.3)
        alone = self.tell("alone", found["here"][1] + 0.3)
        leaves = found["here"][1] + 0.35
        two = leaves + 0.42 * (alone - leaves)
        self.effect(leaves + 0.3, chime(81, 74), 0.08)
        script = {k: JOIN[k] for k in ("hello", "happy", "miss", "home")}
        talks = self.lines(script, "join-them", alone + 0.05, 0.16)
        cues = {"leaves": leaves, "two": two, "hello": talks["hello"][0]}
        self.scene(
            "together", talks["home"][1] + 0.55, lambda t: self.speaking(found | talks, t), 1, cues
        )

    def busy(self) -> None:
        me = self.films["busy-me"]
        self.band("soft")
        whole = self.voices["busy"]
        half = 0.42 * len(whole) / RATE
        self.tell("busy", 0.3)
        press = 0.3 + half + 0.05
        self.effect(press, click(), 0.6)
        times, there = [0, press, press + 0.5], [19.7, 20.9, 21.4]
        self.scene(
            "cannot", press + 0.35, lambda t: {"shot": me.at(float(np.interp(t, times, there)))}, 1
        )
        said = 0.3 + len(whole) / RATE - self.scenes[-1][1] + self.scenes[-1][0]
        found = self.lines(BUSY, "busy-them", said + 0.05, 0.16)
        self.effect(found["halwa"][0] + 0.7, pop(74), 0.25, 0.1)
        self.effect(found["secret"][0] + 1.9, pop(78), 0.25, 0.1)
        cues = {k: v[0] for k, v in found.items()} | {"first": found["day"][0]}
        self.scene(
            "company", found["promise"][1] + 0.35, lambda t: self.speaking(found, t), 0, cues
        )

        self.band("band")
        ends = self.tell("recap", 0.35)
        long = ends - 0.35
        mood, ask = 0.35 + 0.42 * long, 0.35 + 0.62 * long
        self.effect(mood, pop(74), 0.25, 0.3)
        self.effect(ask, pop(78), 0.25, 0.3)
        self.scene(
            "recap",
            ends + 0.5,
            lambda t: {"recap": "shots/recap.png"},
            1,
            {"mood": mood, "ask": ask},
        )
        ends = self.tell("sweater", 0.25)
        hide = 0.25 + 0.5 * (ends - 0.25)
        self.effect(hide, thud(), 0.4)
        self.scene("secret", ends + 0.55, lambda t: {}, -1, {"hide": hide})

    def line(self) -> None:
        long = len(self.voices["phone"]) / RATE
        ends = self.tell("phone", 0.35)
        number, calls = 0.35 + 0.2 * long, 0.35 + 0.52 * long
        for at in range(sum(one.isdigit() for one in self.number)):
            self.effect(number + at * 0.045, bell(76 + [0, 3, 5, 7][at % 4], 0.12), 0.05, 0.2)
        press = ends + 0.4
        stops = self.tell("rings", press + 0.05)
        rings = press + 0.7
        self.effect(press + 0.15, click(), 0.5)
        self.effect(rings, ringing(2.4), 0.09, -0.15)
        shots = {
            "digits": self.number,
            "shot": {"src": "shots/line/today.png"},
            "ring": {"src": "shots/line/rings.png"},
        }
        cues = {"number": number, "calls": calls, "press": press, "rings": rings}
        self.scene("line", max(stops + 0.5, rings + 2.7), lambda t: shots, 1, cues)

    def more(self) -> None:
        self.band("full")
        ends = self.tell("plan", 0.3)
        for at in range(5):
            self.effect(0.4 + at * 0.12, pop(69 + 3 * at), 0.15, -0.6)
        shots = {"plan": "shots/week/plan.png", "calendar": "shots/week/calendar.png"}
        self.scene("plan", ends + 0.6, lambda t: shots, 1, {"calendar": ends - 0.6})
        ends = self.tell("translate", 0.2)
        over = 1.5
        self.effect(0.15, pop(74), 0.2, -0.5)
        self.effect(over, pop(81), 0.2, 0.5)
        self.scene("translate", ends + 0.35, lambda t: {}, -1, {"over": over})
        ends = self.tell("eleven", 0.15)
        self.effect(0.1, thud(), 0.4)
        walls = [f"shots/languages/{LANGUAGES[(i * 5) % 11]}.png" for i in range(18)]
        self.scene("eleven", ends + 0.4, lambda t: {"walls": walls}, "iris")

        ends = self.tell("trust", 0.2)
        stop = ends + 0.08
        ends = self.tell("stop", stop)
        delete = ends + 0.08
        ends = self.tell("delete", delete)
        for at in (0.05, stop, delete):
            self.effect(at, thud(), 0.4)
        self.scene("trust", ends + 0.4, lambda t: {}, 1, {"stop": stop, "delete": delete})

        self.band("still")
        ends = self.tell("today", 0.4)
        turn = ends + 0.35
        self.effect(turn, chime(74, 78, 81, 86), 0.16)
        self.effect(turn, thud(), 0.45)
        self.band("full", turn)
        self.scene("today", turn + 2.5, lambda t: {}, 1, {"line": 0.4, "turn": turn})
        ends = self.tell("end", 0.75)
        site = ends + 0.25
        self.effect(site, chime(81, 86), 0.1)
        self.scene(
            "end", site + 3.1, lambda t: {"small": SMALL}, "iris", {"line": 0.75, "site": site}
        )

    # --- sound

    def mix(self) -> Path:
        count = int(self.now * RATE)
        voices = np.zeros((count, 2), np.float32)

        def add(track, when: float, wave: np.ndarray, loud: float) -> None:
            start = max(0, int(when * RATE))
            wave = wave[: len(track) - start]
            track[start : start + len(wave)] += (wave * loud).astype(np.float32)

        for when, wave, much in self.said:
            add(voices, when, np.stack([wave, wave], 1), much * LOUD / level(wave))
        # The music steps back while someone speaks.
        step = RATE // 50
        whole = count // step
        loud = np.sqrt((voices[: whole * step, 0].reshape(-1, step) ** 2).mean(1)) > 0.008
        ahead = np.convolve(loud, np.ones(31) / 31, "same")
        gain = 1 - 0.73 * np.clip(ahead * 2.2, 0, 1)
        gain[-60:] *= np.linspace(1, 0, 60)
        tune = music(count / RATE, self.parts)[:count]
        tune *= 0.13 / np.sqrt((tune**2).mean())
        smooth = np.interp(np.arange(count) / step, np.arange(whole), gain)[:, None]
        track = voices + (tune * smooth).astype(np.float32)
        for when, wave, much, pan in self.effects:
            add(track, when, wide(wave, pan), much)
        path = self.folder / "mix.f32"
        track.astype(np.float32).tofile(path)
        return path

    def captions(self) -> str:
        """Only what the narrator says. The words of the calls are in the picture."""

        def clock(t: float) -> str:
            return f"00:{int(t // 60):02}:{t % 60:06.3f}"

        cues = [f"{clock(a)} --> {clock(b)} line:4%\n{text}" for a, b, text in self.cues]
        return "WEBVTT\n\n" + "\n\n".join(cues).replace("'", "’") + "\n"

    def at(self, when: float) -> dict:
        place = next(at for at, one in enumerate(self.scenes) if when < one[1])
        starts, _, draw, way, _ = self.scenes[place]
        now = draw(when - starts)
        if way and when - starts < SWEEP:
            before = self.scenes[place - 1]
            now |= {
                "before": before[2](when - before[0]),
                "sweep": (when - starts) / SWEEP,
                "way": way,
            }
        return now


# Node takes the types out of the app's own drawing of the elephant, so that the film uses it.
PLAIN = "const m=require('module');process.stdout.write(m.stripTypeScriptTypes(require('fs').readFileSync(process.argv[1],'utf8')))"


async def draw(edit: Edit, moments: list[float], names: list[Path], sharp: float) -> None:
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
            page = await browser.new_page(
                viewport={"width": 1920, "height": 1080}, device_scale_factor=sharp
            )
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
                if names[at].exists():
                    continue
                await page.evaluate("(now) => window.draw(now)", edit.at(moments[at]))
                await page.screenshot(path=names[at], type="jpeg", quality=96)
            await browser.close()

        await asyncio.gather(*(work(first) for first in range(min(BROWSERS, len(moments)))))


def main() -> None:
    parser = argparse.ArgumentParser(description="Cut the film")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--at", type=float, nargs="+", help="draw only these moments")
    parser.add_argument("--sound", action="store_true", help="only the sound, over these pictures")
    parser.add_argument("--number", default=NUMBER, help="the phone number that is shown")
    parser.add_argument("--name", default="film", help="what the file is called")
    parser.add_argument("--sharp", type=float, default=1, help="2 is 4K")
    args = parser.parse_args()
    folder = args.folder.resolve()
    edit = Edit(folder, args.number)
    edit.build()
    print(f"{edit.now:.1f} s:", ", ".join(f"{name} {start:.1f}" for start, *_, name in edit.scenes))
    if args.at:
        names = [folder / f"at-{when:05.1f}.jpg" for when in args.at]
        for old in names:
            old.unlink(missing_ok=True)
        asyncio.run(draw(edit, args.at, names, args.sharp))
        return
    drawn = folder / f"drawn-{args.name}"
    drawn.mkdir(exist_ok=True)
    count = int(edit.now * FPS)
    if not args.sound:
        for old in drawn.glob("*.jpg"):
            old.unlink()
        moments = [at / FPS for at in range(count)]
        asyncio.run(
            draw(edit, moments, [drawn / f"{at:05}.jpg" for at in range(count)], args.sharp)
        )
    (folder / f"{args.name}.vtt").write_text(edit.captions())
    command = ["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", drawn / "%05d.jpg"]
    command += ["-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", edit.mix()]
    command += ["-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-ar", str(RATE)]
    command += ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]
    command += ["-c:a", "aac", "-b:a", "256k", "-shortest", "-map_metadata", "-1"]
    command += ["-movflags", "+faststart", folder / f"{args.name}.mp4"]
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
