"""Films the app for the video: signing up, the elephant, real calls, the phone line and the week.

It needs the API (with TELL_LIVE=1 and the switches before it), the worker and the web app, on a
local database, which it also fills. The people are made up and their voices are Sarvam's stock
voices. Nothing here clones or uses anyone's voice, and nothing rings a real phone.

    uv run --project backend --with playwright scripts/video/record.py <folder> [home] [setup] ...
"""

import argparse
import asyncio
import base64
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from playwright.async_api import Page, TimeoutError, async_playwright
from script import SAID
from speak import as_text, speak

from elefonto import store
from elefonto.core import judges

SITE = os.environ.get("FILM_SITE", "http://localhost:3000")
PARTS = [
    "home",
    "setup",
    "contacts",
    "circles",
    "switch",
    "elephant",
    "join",
    "busy",
    "line",
    "week",
    "languages",
]
PHONE, DESK = {"width": 390, "height": 790}, {"width": 1440, "height": 900}
LANGUAGES = ["en", "hi", "bn", "ta", "te", "kn", "ml", "mr", "gu", "pa", "od"]

# A microphone that says what we tell it to, and a recorder for all that this page hears. What is
# said here isn't recorded: its clean clip is in the cache already.
SOUND = """
(() => {
  try { localStorage.setItem("tour-asked", "1"); } catch {}
  navigator.clipboard.writeText = async (text) => void (window.__copied = text);
  const start = () => {
    if (window.__sound) return window.__sound;
    const context = new AudioContext({ sampleRate: 48000 });
    const mic = context.createMediaStreamDestination();
    const all = context.createMediaStreamDestination();
    const recorder = new MediaRecorder(all.stream, { audioBitsPerSecond: 256000 });
    const chunks = [];
    recorder.ondataavailable = (event) => chunks.push(event.data);
    window.__sound = { context, mic, all, recorder, chunks, began: 0 };
    recorder.onstart = () => (window.__sound.began = Date.now());
    recorder.start(500);
    const heard = new Set();
    setInterval(() => {
      for (const element of document.querySelectorAll("audio")) {
        const track = element.srcObject?.getAudioTracks?.()[0];
        if (!track || heard.has(track.id)) continue;
        heard.add(track.id);
        context.createMediaStreamSource(new MediaStream([track])).connect(all);
      }
    }, 20);
    return window.__sound;
  };
  navigator.mediaDevices.getUserMedia = async () => start().mic.stream.clone();
  window.__say = async (data) => {
    const { context, mic } = start();
    const bytes = Uint8Array.from(atob(data), (letter) => letter.charCodeAt(0));
    const source = context.createBufferSource();
    source.buffer = await context.decodeAudioData(bytes.buffer);
    source.connect(mic);
    const began = Date.now();
    source.start();
    await new Promise((done) => (source.onended = done));
    return [began, Date.now()];
  };
  window.__quiet = async (gap) => {
    const { context, all } = start();
    const meter = context.createAnalyser();
    meter.fftSize = 2048;
    context.createMediaStreamSource(all.stream).connect(meter);
    const wave = new Float32Array(meter.fftSize);
    let spoke = false, last = performance.now();
    const began = last;
    while ((!spoke || performance.now() - last < gap) && performance.now() - began < 25000) {
      meter.getFloatTimeDomainData(wave);
      if (Math.hypot(...wave) / Math.sqrt(wave.length) > 0.008) {
        spoke = true;
        last = performance.now();
      }
      await new Promise((done) => setTimeout(done, 30));
    }
    return spoke;
  };
  window.__heard = async () => {
    const { recorder, chunks, began } = start();
    await new Promise((done) => {
      recorder.onstop = done;
      recorder.stop();
    });
    const bytes = new Uint8Array(await new Blob(chunks).arrayBuffer());
    let text = "";
    for (let at = 0; at < bytes.length; at += 32768)
      text += String.fromCharCode(...bytes.subarray(at, at + 32768));
    return [began, btoa(text)];
  };
})();
"""


class Window:
    """One browser window, filmed."""

    def __init__(self, page: Page, folder: Path, name: str) -> None:
        self.page, self.name = page, name
        self.folder = folder / name
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in self.folder.glob("*.jpg"):
            old.unlink()
        self.frames: list[float] = []
        self.events: list[tuple[float, str]] = []

    async def film(self) -> None:
        self.session = await self.page.context.new_cdp_session(self.page)
        self.session.on("Page.screencastFrame", self._frame)
        await self.session.send("Page.startScreencast", {"format": "jpeg", "quality": 90})

    def _frame(self, event) -> None:
        path = self.folder / f"{len(self.frames):05}.jpg"
        self.frames.append(event["metadata"]["timestamp"])
        path.write_bytes(base64.b64decode(event["data"]))
        asyncio.ensure_future(
            self.session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
        )

    def mark(self, what: str) -> None:
        self.events.append((time.time(), what))
        print(f"  {self.name}: {what}", flush=True)

    async def still(self, name: str) -> None:
        await self.page.screenshot(path=self.folder / f"{name}.png")

    async def press(self, name: str, pause: float = 0.5, exact: bool = True) -> None:
        button = self.page.get_by_role("button", name=name, exact=exact)
        button = button.or_(self.page.get_by_role("link", name=name, exact=exact))
        await self.touch(button.locator("visible=true").first, pause)

    async def touch(self, what, pause: float = 0.5) -> None:
        await what.wait_for(timeout=30_000)
        await asyncio.sleep(pause)
        await what.scroll_into_view_if_needed()
        box = await what.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.events.append((time.time(), f"tap {x:.0f} {y:.0f}"))
        await what.click()

    async def title(self, words: str, seconds: float = 40) -> None:
        heading = self.page.get_by_role("heading", name=words).locator("visible=true")
        await heading.first.wait_for(timeout=seconds * 1000)
        self.mark(words)

    async def say(self, clips: dict[str, str], what: str) -> None:
        began, ended = await self.page.evaluate("(data) => window.__say(data)", clips[what])
        self.events += [(began / 1000, f"say {what}"), (ended / 1000, f"said {what}")]

    async def quiet(self, seconds: float = 0.7) -> bool:
        """Wait until the AI has spoken and then said nothing for a while."""
        return await self.page.evaluate("(gap) => window.__quiet(gap)", seconds * 1000)

    async def keep(self, sound: bool = False) -> None:
        await self.session.send("Page.stopScreencast")
        notes = {"frames": self.frames, "events": self.events}
        if sound:
            began, data = await self.page.evaluate("() => window.__heard()")
            (self.folder / "sound.webm").write_bytes(base64.b64decode(data))
            notes["sound"] = began / 1000
        (self.folder / "notes.json").write_text(json.dumps(notes, ensure_ascii=False))
        print(f"  {self.name}: {len(self.frames)} frames", flush=True)


async def speech() -> dict[str, str]:
    return {name: as_text(await speak(*one)) for name, one in SAID.items()}


async def named(route) -> None:
    """Rohan is also the name that the app makes up, and it greets nobody by that one."""
    if route.request.method != "GET":
        return await route.fallback()
    answer = await route.fetch()
    if not answer.ok:
        return await route.fulfill(response=answer)
    await route.fulfill(response=answer, json=await answer.json() | {"name_is_made_up": False})


class Set:
    def __init__(self, browser, folder: Path) -> None:
        self.browser, self.folder = browser, folder

    async def window(self, name: str, size=PHONE, **options) -> Window:
        # Chrome films at the sharpness of the real screen, and ignores one that Playwright sets.
        context = await self.browser.new_context(no_viewport=True, **options)
        await context.add_init_script(SOUND)
        await context.route("**/api/me", named)
        page = await context.new_page()
        session = await context.new_cdp_session(page)
        await session.send(
            "Emulation.setDeviceMetricsOverride", {**size, "deviceScaleFactor": 0, "mobile": False}
        )
        return Window(page, self.folder, name)


async def account(one: Window, step: str = "done", language: str = "en") -> int:
    """A space that is kept with an account, without Google: only a local database allows that."""
    await one.page.goto(f"{SITE}/welcome")
    request = one.page.request
    response = await request.post(f"{SITE}/api/visit")
    assert response.ok, await response.text()
    unique = f"Film {''.join(chr(97 + int(one, 16)) for one in uuid4().hex[:12])}"
    made = await request.patch(f"{SITE}/api/me", data={"name": unique, "language": language})
    assert made.ok, await made.text()
    [found] = await store._send("GET", "users", params={"name": f"eq.{unique}", "select": "id"})
    values = {"name": "Rohan", "auth_user_id": str(uuid4()), "expires_at": None}
    values |= {"setup_step": step, "timezone": "Asia/Kolkata", "adult_said_at": store._now()}
    await store._send("PATCH", "users", params={"id": f"eq.{found['id']}"}, json=values)
    return found["id"]


# Who they are, how many days ago they talked, the latest first, and how often is wanted.
FAMILY = {
    "Mammi": ("mother", "60_74", "hi", (9, 16, 21, 27), 7),
    "Papa": ("father", "60_74", "hi", (3, 10, 18), 7),
    "Nani": ("grandmother", "75_plus", "hi", (4, 9, 16, 22), 10),
    "Didi": ("sister", "18_39", "en", (2, 8, 15, 23), 14),
}


async def family(user: int) -> dict[str, int]:
    """Rohan's people, all of whom said yes. The notes and kept lines are the judges' samples."""
    found = {}
    now = datetime.now(UTC)
    for name, (relation, age, language, talked, every) in FAMILY.items():
        ago = [(now - timedelta(days=days)).isoformat() for days in talked]
        values = {"consent_at": ago[-1], "mood_told_at": ago[-1], "last_talked_at": ago[0]}
        values |= {"every_days": every, "is_adult": True, "timezone": "Asia/Kolkata"}
        always = {"days": list(range(7)), "from": "00:00", "to": "23:59"}  # whenever we film
        values |= {"availability": {"usual": [always]}, "translate_calls": False}
        person = await store.add_person(
            user, name=name, relation=relation, age_group=age, language=language, **values
        )
        found[name] = person.id
        talks = [{"person_id": person.id, "talked_at": when} for when in ago]
        await store._send("POST", "talks", json=talks)
    for one in judges.FAMILY:
        lines = [(False, *line) for line in one.kept] + (
            [(True, *one.letter)] if one.letter else []
        )
        for is_letter, days, text in lines:
            when = (now - timedelta(days=days)).isoformat()
            row = {"person_id": found[one.name], "text": text, "is_letter": is_letter}
            await store._send("POST", "moments", json=[row | {"created_at": when}])
    return found


async def home(place: Set, clips) -> None:
    """The front page, as somebody new sees it."""
    one = await place.window("home", DESK)
    await one.page.goto(f"{SITE}/welcome")
    await asyncio.sleep(2)
    await one.film()
    await asyncio.sleep(1.5)
    google = one.page.get_by_role("link", name="Google").locator("visible=true").first
    google = google.or_(one.page.get_by_role("button", name="Google").first).first
    box = await google.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    one.events.append((time.time(), f"tap {x:.0f} {y:.0f}"))
    await one.page.mouse.move(x, y, steps=12)
    await asyncio.sleep(1.5)
    await one.still("top")
    await one.keep()


async def setup(place: Set, clips) -> None:
    one = await place.window("setup")
    page = one.page
    await account(one, step="name")
    await page.goto(f"{SITE}/setup")
    await one.title("What do they call you?")
    await one.film()
    name = page.locator("#name:visible")
    await name.fill("")
    await asyncio.sleep(0.5)
    one.mark("types")
    await name.press_sequentially("Rohan", delay=90)
    await one.press("Next", 0.4)
    await one.title("Check your sound")
    await one.press("Skip this step", 0.2)
    await one.title("When your phone may ring")
    await one.press("Skip this step", 0.2)
    await one.title("Open calls in your own voice")
    await one.press("Skip this step", 0.2)
    await one.title("Who do you want to talk to more?")
    people = [
        ("Mammi", "mother", "60_74"),
        ("Papa", "father", "60_74"),
        ("Nani", "grandmother", "75_plus"),
    ]
    for at_person, (who, relation, age) in enumerate(people):
        await one.press("Add someone else" if at_person else "Add someone", 0.35)
        form = page.locator("form:visible")
        await form.locator("[name=name]").wait_for()
        one.mark(f"form {who}")
        await form.locator("[name=name]").press_sequentially(who, delay=70)
        choices = form.locator("select")
        for at, choice in enumerate(["hi", relation, age, "Asia/Kolkata"]):
            await asyncio.sleep(0.2)
            await choices.nth(at).select_option(choice)
        await one.press("Add them", 0.3)
        await one.title("Send the invitations")
        await one.press("Next", 0.3)
        await one.title("Who do you want to talk to more?")
        one.mark(f"added {who}")
    await asyncio.sleep(1.5)
    await one.still("people")
    await one.keep()


# Somebody's contacts, all made up. India gives nobody a number like these.
CONTACTS = [
    "Anjali Office",
    "Bunty Cricket",
    "Chachu",
    "Didi",
    "Mammi",
    "Nani Ghar",
    "Papa",
    "Raju Plumber",
]


async def contacts(place: Set, clips) -> None:
    """Picking people from the contacts, and what each of them is called."""
    one = await place.window("contacts")
    page = one.page
    await account(one, step="people")
    await page.goto(f"{SITE}/setup")
    await one.title("Who do you want to talk to more?")
    file = place.folder / "contacts.vcf"
    cards = [
        f"BEGIN:VCARD\r\nVERSION:3.0\r\nFN:{name}\r\nTEL:+91 99999 0000{at}\r\nEND:VCARD\r\n"
        for at, name in enumerate(CONTACTS)
    ]
    file.write_text("".join(cards))
    await one.film()
    await asyncio.sleep(0.6)
    await page.locator("input[type=file]").first.set_input_files(file)
    await one.title("Who do you want to add?")
    await asyncio.sleep(0.5)
    for who in ("Didi", "Mammi", "Nani Ghar", "Papa"):
        await one.touch(page.locator("label:visible").filter(has_text=who).first, 0.22)
        one.mark(f"ticked {who}")
    await asyncio.sleep(0.4)
    await one.still("ticked")
    await one.touch(page.locator("form:visible button[type=submit]").first, 0.2)
    await one.title("What are their names?")
    await asyncio.sleep(0.8)
    await one.still("names")
    await one.keep()


async def circles(place: Set, clips) -> None:
    """Making a group of friends, and then all of one's groups."""
    one = await place.window("circles")
    page = one.page
    user = await account(one)
    people = await family(user)
    for name in ("Anjali", "Bunty", "Kabir"):
        person = await store.add_person(
            user,
            name=name,
            relation="friend",
            age_group="18_39",
            language="hi",
            is_adult=True,
            timezone="Asia/Kolkata",
            consent_at=store._now(),
            mood_told_at=store._now(),
        )
        people[name] = person.id
    await page.goto(f"{SITE}/calendar/week?group=new")
    chip = page.locator("label:visible").filter(has_text="Friends").first
    await chip.wait_for()
    await one.film()
    await one.touch(chip, 0.6)
    name = page.locator("form:visible input:not([type=radio]):not([type=checkbox])").first
    await name.press_sequentially("College friends", delay=45)
    one.mark("named")
    for who in ("Anjali", "Bunty", "Kabir"):
        await one.touch(page.locator("form:visible label").filter(has_text=who).first, 0.2)
        one.mark(f"ticked {who}")
    await asyncio.sleep(0.6)
    await one.still("made")
    await one.keep()


async def switch(place: Set, clips) -> None:
    """The user lets the number answer, in Settings."""
    one = await place.window("switch")
    page = one.page
    user = await account(one)
    await store._send("PATCH", "users", params={"id": f"eq.{user}"}, json={"phone_access": True})
    await page.goto(f"{SITE}/settings")
    box = page.locator("label:visible").filter(has_text="My people can ring").first
    try:
        await box.wait_for(timeout=6000)
    except TimeoutError:  # it stands in a fold
        for fold in await page.locator("summary:visible").all():
            await fold.click()
        await box.wait_for(timeout=6000)
    await box.evaluate("(one) => one.scrollIntoView({block: 'center'})")
    await one.film()
    await asyncio.sleep(0.8)
    await one.still("off")
    await one.touch(box.locator("input"), 0.2)
    await page.get_by_text("calls a day").or_(page.get_by_text("a day")).first.wait_for()
    await asyncio.sleep(1)
    await box.evaluate("(one) => one.scrollIntoView({block: 'center'})")
    await one.still("on")
    one.mark("on")
    await one.keep()


async def elephant(place: Set, clips) -> None:
    """A live talk: he makes a reminder, says who is waiting, and opens the call."""
    one = await place.window("elephant")
    await family(await account(one))
    await one.page.goto(SITE)
    button = one.page.locator("[data-tour=elephant]").locator("visible=true").first
    await button.wait_for()
    await asyncio.sleep(3.5)  # he waves first
    await one.film()
    await asyncio.sleep(1)
    await one.touch(button, 0.5)
    await one.page.get_by_text("I’m listening").first.wait_for(timeout=30_000)
    one.mark("listens")
    await asyncio.sleep(1.2)
    for what in ("remind", "who", "yes-call"):
        await one.say(clips, what)
        spoke = await one.quiet(1.1)
        one.mark(f"answered {what} {spoke}")
        await one.still(what)
        if "/ring" in one.page.url:
            break
    try:
        await one.page.wait_for_url("**/ring**", timeout=8000)
    except TimeoutError:  # he asks once more before a call
        await one.say(clips, "yes-call")
        await one.page.wait_for_url("**/ring**", timeout=20_000)
    one.mark("ring page")
    await asyncio.sleep(2)
    await one.keep(sound=True)


async def call(place: Set, clips, *, joins: bool) -> None:
    kind = "join" if joins else "busy"
    me = await place.window(f"{kind}-me")
    people = await family(await account(me))
    await me.page.goto(f"{SITE}/ring?person={people['Mammi']}")
    await me.page.get_by_role("button", name="Make a call link").wait_for()
    await me.film()
    await asyncio.sleep(0.8)
    await me.press("Make a call link")
    await me.title("the link")
    await me.still("link")
    await me.press("Copy link", 0.8)
    link = await me.page.evaluate("window.__copied")
    them = await place.window(f"{kind}-them")
    await them.page.goto(link)
    await them.film()
    await asyncio.sleep(1)
    await them.press("बात करें")
    them.mark("answered")
    await me.title("answered")
    await them.quiet(1.2)
    await them.say(clips, "yes")
    await me.page.get_by_role("button", name="Join", exact=True).wait_for(timeout=20_000)
    me.mark("asked")
    if joins:
        await asyncio.sleep(1.5)
        await me.press("Join", 0.3)
        await me.page.get_by_text("AI has left").first.wait_for(timeout=30_000)
        me.mark("alone")
        await asyncio.sleep(0.4)
        await me.say(clips, "hello")
        await them.say(clips, "happy")
        await me.say(clips, "miss")
        await them.say(clips, "home")
        await asyncio.sleep(1.5)
    else:
        await asyncio.sleep(1)
        await me.press("Not now", 0.3)
        for what in ("halwa", "likes", "secret", "bye"):
            await them.quiet(1.0)
            await them.say(clips, what)
        await me.page.get_by_text("Mood").first.wait_for(timeout=90_000)
        me.mark("recap")
        await asyncio.sleep(2)
        await me.page.screenshot(path=place.folder / "recap.png", full_page=True)
    await asyncio.gather(me.keep(), them.keep(sound=True))


async def line(place: Set, clips) -> None:
    """Mammi rings the number, and the app says so. The caller is only a request with a made-up
    number. In the second part the browser answers instead of the server, so nothing is rung."""
    one = await place.window("line")
    user = await account(one)
    people = await family(user)
    values = {"phone_access": True, "line_on": True}
    await store._send("PATCH", "users", params={"id": f"eq.{user}"}, json=values)
    phone = f"+9199999{user % 100000:05}"
    path = f"{SITE}/api/people/{people['Mammi']}"
    saved = await one.page.request.put(f"{path}/phone", data={"phone": phone})
    if not saved.ok:
        saved = await one.page.request.patch(path, data={"phone": phone})
    print("  number saved", saved.status, flush=True)
    await one.page.goto(SITE)
    await asyncio.sleep(3.5)
    await one.film()
    await asyncio.sleep(0.8)
    secret = os.environ["SHARED_LINE_HOOK_SECRET"]
    rang = await one.page.request.post(
        f"{SITE}/api/line/start",
        data={"phone": phone},
        headers={"authorization": f"Bearer {secret}"},
    )
    print("  the agent was told", (await rang.text())[:300], flush=True)
    await one.page.evaluate("window.dispatchEvent(new Event('focus'))")
    await asyncio.sleep(3)
    await one.still("today")
    one.mark("on the line")
    await one.touch(one.page.locator("a[href^='/live#']").locator("visible=true").first)
    await asyncio.sleep(3)
    await one.still("live")
    one.mark("live")
    state = {"now": None}

    async def ring(route) -> None:
        if route.request.method == "POST":
            state["now"] = "ringing"
            await route.fulfill(status=204)
        else:
            await route.fulfill(json={"on": True, "cannot": None, "state": state["now"]})

    async def me(route) -> None:
        answer = await route.fetch()
        await route.fulfill(
            response=answer,
            json=await answer.json() | {"rings_phones": True, "name_is_made_up": False},
        )

    await one.page.route("**/phone-ring", ring)
    await one.page.route("**/api/me", me)
    await one.page.goto(f"{SITE}/people/{people['Mammi']}")
    fold = one.page.get_by_text("rings their phone").locator("visible=true").first
    await fold.wait_for()
    await fold.scroll_into_view_if_needed()
    await asyncio.sleep(1)
    one.mark("fold")
    await fold.click()
    await asyncio.sleep(0.6)
    number = one.page.locator("input[name=phone]:visible")
    await number.scroll_into_view_if_needed()
    await number.press_sequentially("99999 00000", delay=60)
    await one.press("Ring their phone once", 0.4)
    await one.page.get_by_text("is ringing them").wait_for()
    one.mark("rings")
    await asyncio.sleep(1.5)
    await one.still("rings")
    await one.keep()


async def week(place: Set, clips) -> None:
    """On a computer: the family's plan, the calendar, a person's page and Today."""
    one = await place.window("week", DESK)
    people = await family(await account(one))
    request = one.page.request
    new = {"kind": "family", "name": "Our family", "about": "Sunday calls with Nani"}
    new |= {"timezone": "Asia/Kolkata", "people": list(people.values())}
    new |= {"callers": [{"person_id": people["Papa"]}, {"person_id": people["Didi"]}]}
    made = await request.post(f"{SITE}/api/circles", data=new)
    assert made.ok, await made.text()
    await one.page.goto(SITE)
    await asyncio.sleep(4)
    await one.still("today")
    await one.page.goto(f"{SITE}/people/{people['Nani']}")
    await asyncio.sleep(3)
    await one.still("person")
    await one.page.goto(f"{SITE}/people")
    await one.page.get_by_text("Our family").locator("visible=true").first.wait_for()
    await one.film()
    await asyncio.sleep(1)
    await one.touch(one.page.get_by_text("Our family").locator("visible=true").first)
    await one.title("Our family")
    await one.press("Plan our week", 1)
    await one.page.get_by_role("button", name="Use this plan").wait_for(timeout=30_000)
    one.mark("plan")
    await asyncio.sleep(1.5)
    await one.still("plan")
    await one.press("Use this plan", 0.5)
    await one.page.wait_for_url("**/calendar**")
    one.mark("calendar")
    await asyncio.sleep(3)
    await one.still("calendar")
    await one.keep()


async def languages(place: Set, clips) -> None:
    """The same screen in each language."""
    one = await place.window("languages")
    await family(await account(one))
    for code in LANGUAGES:
        made = await one.page.request.patch(f"{SITE}/api/me", data={"language": code})
        assert made.ok, await made.text()
        await one.page.goto(SITE)
        await asyncio.sleep(3.2)
        await one.still(code)
    print("  languages done", flush=True)


async def main(folder: Path, parts: list[str]) -> None:
    if not os.environ.get("SUPABASE_URL", "").startswith("http://127.0.0.1:"):
        raise SystemExit("Only on a local database: this makes accounts")
    clips = await speech()
    work = {"home": home, "setup": setup, "elephant": elephant, "line": line, "week": week}
    work |= {"languages": languages, "contacts": contacts, "circles": circles, "switch": switch}
    work |= {
        "join": lambda *all: call(*all, joins=True),
        "busy": lambda *all: call(*all, joins=False),
    }
    async with async_playwright() as play:

        async def one(part: str) -> None:
            sharp = 2 if part in ("home", "week") else 3
            browser = await play.chromium.launch(
                channel="chrome",
                args=[
                    "--autoplay-policy=no-user-gesture-required",
                    f"--force-device-scale-factor={sharp}",
                    "--hide-scrollbars",
                ],
            )
            try:
                await work[part](Set(browser, folder), clips)
                print(f"DONE {part}", flush=True)
            except Exception as problem:  # noqa: BLE001  one shot may fail, the others go on
                print("FAILED", part, str(problem)[:700], flush=True)
                for at, context in enumerate(browser.contexts):
                    await context.pages[0].screenshot(path=folder / f"failed-{part}-{at}.png")
            await browser.close()

        await asyncio.gather(*map(one, parts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Film the app")
    parser.add_argument("folder", type=Path)
    parser.add_argument("parts", nargs="*", default=PARTS)
    args = parser.parse_args()
    (args.folder / "shots").mkdir(parents=True, exist_ok=True)
    asyncio.run(main(args.folder / "shots", args.parts))
