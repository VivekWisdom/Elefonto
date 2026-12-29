"""Films the app for the "How it works" video: a real setup, three real calls, a reminder that is
said aloud, and a family's week.

It needs the API (with TELL=1), the worker and the web app, on a local database, which it also
fills. The people are made up and their voices are Sarvam's stock voices. Nothing here clones or
uses anyone's voice.

    uv run --project backend --with playwright scripts/video/record.py <folder> [setup] [join] ...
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

from playwright.async_api import Page, async_playwright
from speak import as_text, speak

from elefonto import store
from elefonto.core.language import Language

SITE = "http://localhost:3000"
PARTS = ["setup", "join", "busy", "direct", "tell", "week"]
PHONE = {"width": 390, "height": 760}
MOTHER, SON = "suman_hi_companion", "rahul_hi_conversational"
HINDI, ENGLISH = Language.HINDI, Language.ENGLISH
SAID = {
    "yes": (MOTHER, HINDI, "happy", "हाँ हाँ, बोलो।"),
    "hello": (SON, HINDI, "happy", "हैलो मम्मी! कैसी हो आप?"),
    "happy": (MOTHER, HINDI, "excited", "अरे बेटा! कितने दिन बाद फ़ोन किया! मैं एकदम ठीक हूँ।"),
    "son": (SON, HINDI, "happy", "आपकी बहुत याद आ रही थी।"),
    # Nothing that is in the practice person's sample notes, or the AI asks about both at once.
    "temple": (MOTHER, HINDI, "happy", "बहुत अच्छा! आज मैंने गाजर का हलवा बनाया।"),
    "secret": (
        MOTHER,
        HINDI,
        "happy",
        "और सुनो, रोहन को मत बताना, मैं उसके लिए स्वेटर बुन रही हूँ। सरप्राइज़ है!",
    ),
    "bye": (MOTHER, HINDI, "happy", "अच्छा, अब मैं रखती हूँ। नमस्ते।"),
    # The call between two accounts.
    "ring-her": (MOTHER, HINDI, "excited", "हैलो बेटा! आज तो तूने दिन बना दिया!"),
    "ring-him": (SON, HINDI, "happy", "मम्मी! बस, आपकी आवाज़ सुननी थी।"),
    "remind": (SON, ENGLISH, "happy", "Remind me to call Mammi on Sunday at six in the evening."),
}

# A microphone that says what we tell it to, and a recorder for all that this page hears and says.
SOUND = """
(() => {
  const start = () => {
    if (window.__sound) return window.__sound;
    const context = new AudioContext({ sampleRate: 48000 });
    const mic = context.createMediaStreamDestination();
    const all = context.createMediaStreamDestination();
    const recorder = new MediaRecorder(all.stream, { audioBitsPerSecond: 160000 });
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
    const { context, mic, all } = start();
    const bytes = Uint8Array.from(atob(data), (letter) => letter.charCodeAt(0));
    const source = context.createBufferSource();
    source.buffer = await context.decodeAudioData(bytes.buffer);
    source.connect(mic);
    source.connect(all);
    const began = Date.now();
    source.start();
    await new Promise((done) => (source.onended = done));
    return [began, Date.now()];
  };
  window.__heard = async () => {
    const { recorder, chunks, began } = window.__sound;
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


class Phone:
    """One browser window, filmed."""

    def __init__(self, page: Page, folder: Path, name: str) -> None:
        self.page, self.name = page, name
        self.folder = folder / name
        self.folder.mkdir(parents=True, exist_ok=True)
        self.frames: list[float] = []
        self.events: list[tuple[float, str]] = []

    async def film(self) -> None:
        self.film_session = await self.page.context.new_cdp_session(self.page)
        self.film_session.on("Page.screencastFrame", self._frame)
        await self.film_session.send("Page.startScreencast", {"format": "jpeg", "quality": 92})

    def _frame(self, event) -> None:
        when = event["metadata"]["timestamp"]
        path = self.folder / f"{len(self.frames):05}.jpg"
        self.frames.append(when)
        path.write_bytes(base64.b64decode(event["data"]))
        asyncio.ensure_future(
            self.film_session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
        )

    def mark(self, what: str) -> None:
        self.events.append((time.time(), what))
        print(f"  {self.name}: {what}", flush=True)

    async def press(self, name: str, pause: float = 0.5, exact: bool = True) -> None:
        button = self.page.get_by_role("button", name=name, exact=exact)
        button = button.or_(self.page.get_by_role("link", name=name, exact=exact))
        button = button.locator("visible=true")
        await button.first.wait_for(timeout=30_000)
        await asyncio.sleep(pause)
        await button.first.scroll_into_view_if_needed()
        box = await button.first.bounding_box()
        self.events.append(
            (
                time.time(),
                f"tap {box['x'] + box['width'] / 2:.0f} {box['y'] + box['height'] / 2:.0f}",
            )
        )
        await button.first.click()

    async def title(self, words: str, seconds: float = 40) -> None:
        await (
            self.page.get_by_role("heading", name=words)
            .locator("visible=true")
            .first.wait_for(timeout=seconds * 1000)
        )
        self.mark(words)

    async def say(self, clips: dict[str, str], what: str) -> None:
        began, ended = await self.page.evaluate("(data) => window.__say(data)", clips[what])
        self.events += [(began / 1000, f"say {what}"), (ended / 1000, f"said {what}")]

    async def keep(self, sound: bool) -> None:
        await self.film_session.send("Page.stopScreencast")
        notes = {"frames": self.frames, "events": self.events}
        if sound:
            began, data = await self.page.evaluate("() => window.__heard()")
            (self.folder / "sound.webm").write_bytes(base64.b64decode(data))
            notes["sound"] = began / 1000
        (self.folder / "notes.json").write_text(json.dumps(notes, ensure_ascii=False))
        print(f"  {self.name}: {len(self.frames)} frames", flush=True)


async def speech() -> dict[str, str]:
    return {
        name: as_text(await speak(speaker, text, language, feeling))
        for name, (speaker, language, feeling, text) in SAID.items()
    }


async def window(browser, folder: Path, name: str, **options) -> Phone:
    # Chrome films at the sharpness of the real screen, and ignores one that Playwright sets.
    context = await browser.new_context(no_viewport=True, **options)
    await context.add_init_script(SOUND)
    page = await context.new_page()
    size = await context.new_cdp_session(page)
    await size.send(
        "Emulation.setDeviceMetricsOverride", {**PHONE, "deviceScaleFactor": 0, "mobile": False}
    )
    return Phone(page, folder, name)


async def space(phone: Phone) -> None:
    await phone.page.goto(SITE)
    response = await phone.page.request.post(f"{SITE}/api/visit")
    assert response.ok, await response.text()


async def account(phone: Phone, name: str, language: str = "en", step: str = "done") -> int:
    """A space that is kept with an account, without Google: only a local database allows that."""
    await space(phone)
    request = phone.page.request
    unique = f"Film {''.join(chr(97 + int(one, 16)) for one in uuid4().hex[:12])}"
    made = await request.patch(f"{SITE}/api/me", data={"name": unique, "language": language})
    assert made.ok, await made.text()
    [found] = await store._send("GET", "users", params={"name": f"eq.{unique}", "select": "id"})
    values = {"name": name, "auth_user_id": str(uuid4()), "expires_at": None}
    values |= {"setup_step": step, "timezone": "Asia/Kolkata", "adult_said_at": store._now()}
    await store._send("PATCH", "users", params={"id": f"eq.{found['id']}"}, json=values)
    return found["id"]


async def friend(user: int, name: str, relation: str, days: int, **values) -> int:
    """Someone on their list who said yes, and with whom they talked that many days ago."""
    talked = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    now = store._now()
    values |= {"consent_at": now, "mood_told_at": now, "last_talked_at": talked}
    person = await store.add_person(
        user, name=name, relation=relation, age_group="60_74", language="hi", **values
    )
    await store.note_talk(person.id, talked)
    return person.id


async def setup(browser, folder: Path) -> None:
    phone = await window(browser, folder, "setup")
    page = phone.page
    await account(phone, "Rohan", step="how")
    await page.goto(f"{SITE}/setup")
    await phone.title("You send them a call link")
    await phone.film()
    for _ in range(3):
        await phone.press("Next", 0.9)
    await phone.title("What is kept")
    await phone.press("Next", 1)
    await phone.title("What do they call you?")
    name = page.locator("#name:visible")
    await name.fill("")
    await name.press_sequentially("Rohan", delay=140)
    await phone.press("Next", 0.7)
    await phone.title("Check your sound")
    await phone.press("Skip this step", 0.9)
    await phone.title("When your phone may ring")
    await phone.press("Skip this step", 0.9)
    await phone.title("Open calls in your own voice")
    await phone.press("Skip this step", 1.6)
    await phone.title("Who do you want to talk to more?")
    await phone.press("Add someone", 0.7)
    await phone.title("Add someone")
    form = page.locator("form:visible")
    await form.locator("[name=name]").press_sequentially("Nani", delay=140)
    choices = form.locator("select")
    for at, choice in enumerate(["hi", "grandmother", "75_plus", "Asia/Kolkata"]):
        await asyncio.sleep(0.45)
        await choices.nth(at).evaluate("(one) => one.scrollIntoView({ block: 'center' })")
        await choices.nth(at).select_option(choice)
    await phone.press("Add them", 0.6)
    await phone.title("Send the invitations")
    await asyncio.sleep(2)
    await phone.press("Next", 1)
    await phone.title("Who do you want to talk to more?")
    await phone.press("Next", 1)
    await phone.title("Try a call")
    await asyncio.sleep(1.5)
    await phone.keep(sound=False)


async def call(browser, folder: Path, clips: dict[str, str], *, joins: bool) -> None:
    kind = "join" if joins else "busy"
    me = await window(browser, folder, f"{kind}-me")
    await space(me)
    request = me.page.request
    await request.patch(f"{SITE}/api/me", data={"name": "रोहन"})
    await request.put(f"{SITE}/api/me/setup", data={"step": "done", "paused": False})
    person = (await (await request.get(f"{SITE}/api/people")).json())[0]
    made = await request.patch(f"{SITE}/api/people/{person['id']}", data={"language": "hi"})
    assert made.ok, await made.text()
    await me.page.goto(f"{SITE}/ring")
    await me.page.get_by_role("button", name="Ring them").wait_for()
    await me.film()
    await asyncio.sleep(0.8)
    await me.press("Ring them")
    link = me.page.locator("a[href*='/call?in=']")
    await link.wait_for()
    them = await window(browser, folder, f"{kind}-them")
    # Only the user may answer a practice call, so this window is another tab of the same browser.
    await them.page.context.add_cookies(await me.page.context.cookies())
    await them.page.goto(await link.evaluate("(one) => one.href"))
    await them.film()
    await asyncio.sleep(1)
    await them.press("बात करें")
    them.mark("answered")
    await me.title("answered")
    await quiet(them, 1.5)
    await them.say(clips, "yes")
    await me.page.get_by_role("button", name="Join", exact=True).wait_for(timeout=20_000)
    me.mark("asked")
    if joins:
        await asyncio.sleep(3)
        await me.press("Join")
        await me.page.get_by_text("The AI has left").wait_for(timeout=30_000)
        me.mark("alone")
        await asyncio.sleep(0.4)
        await me.say(clips, "hello")
        await them.say(clips, "happy")
        await me.say(clips, "son")
        await asyncio.sleep(1.5)
    else:
        await asyncio.sleep(2)
        await me.press("Not now")
        for what in ("temple", "secret", "bye"):
            await quiet(them, 1.2)
            await them.say(clips, what)
        await me.page.get_by_text("Mood").first.wait_for(timeout=60_000)
        me.mark("recap")
        await asyncio.sleep(2)
        await me.page.screenshot(path=folder / "recap.png", full_page=True)
        # Down to the last line of the recap, if the phone is too small for it.
        await me.page.evaluate(
            """() => [...document.querySelectorAll("main section")]
              .filter((one) => one.offsetParent)
              .at(-1)
              ?.scrollIntoView({ behavior: "smooth", block: "nearest" })"""
        )
        await asyncio.sleep(1.5)
    await asyncio.gather(me.keep(sound=False), them.keep(sound=True))


async def direct(browser, folder: Path, clips: dict[str, str]) -> None:
    """Two people with accounts ring each other. No AI is in it."""
    me, them = [await window(browser, folder, f"direct-{who}") for who in ("me", "them")]
    mine, theirs = await account(me, "Rohan"), await account(them, "मम्मी", "hi")
    mother = await friend(mine, "Mammi", "mother", 6, linked_user_id=theirs)
    await friend(theirs, "रोहन", "son", 6, linked_user_id=mine)
    await them.page.goto(SITE)
    await me.page.goto(f"{SITE}/talk?person={mother}")
    await me.page.get_by_role("button", name="Call now").wait_for()
    await asyncio.gather(me.film(), them.film())
    await asyncio.sleep(1)
    await me.press("Call now")
    ringing = them.page.get_by_role("alertdialog")
    await ringing.wait_for(timeout=20_000)
    them.mark("rings")
    await asyncio.sleep(2)
    await them.press(await ringing.locator("a,button").first.inner_text())
    them.mark("pressed")
    await them.page.wait_for_url("**/talk**")
    await asyncio.sleep(1.5)
    await them.press("फ़ोन उठाएँ")
    await me.page.get_by_role("heading", name="talking").wait_for(timeout=20_000)
    me.mark("talking")
    await asyncio.sleep(1)
    await them.say(clips, "ring-her")
    await me.say(clips, "ring-him")
    await asyncio.sleep(1.5)
    await asyncio.gather(me.keep(sound=False), them.keep(sound=True))


async def family(user: int) -> dict[str, int]:
    """Rohan's people, as on the tour."""
    people = {"Mammi": ("mother", 6), "Papa": ("father", 3), "Nani": ("grandmother", 9)}
    people |= {"Didi": ("sister", 2), "Asha Mausi": ("aunt", 12)}
    return {
        name: await friend(user, name, relation, days) for name, (relation, days) in people.items()
    }


async def tell(browser, folder: Path, clips: dict[str, str]) -> None:
    me = await window(browser, folder, "tell")
    await family(await account(me, "Rohan"))
    await me.page.goto(SITE)
    await me.page.get_by_text("Tell me what to do").locator("visible=true").wait_for()
    await me.film()
    await asyncio.sleep(1.2)
    await me.press("Tell me what to do", exact=False)
    await me.title("What shall I do?")
    await me.press("Say it", 0.8)
    await asyncio.sleep(0.6)
    await me.say(clips, "remind")
    await me.press("Stop", 0.4)
    await me.title("Remind me")
    await asyncio.sleep(2)
    await me.press("Save", 0.8)
    await asyncio.sleep(3)
    await me.page.screenshot(path=folder / "tell.png")
    await me.keep(sound=True)


async def week(browser, folder: Path) -> None:
    me = await window(browser, folder, "week")
    people = await family(await account(me, "Rohan"))
    new = {"kind": "family", "name": "Our family", "about": "Sunday calls with Nani"}
    new |= {"timezone": "Asia/Kolkata", "people": list(people.values())}
    new |= {"callers": [{"person_id": people["Papa"]}, {"person_id": people["Didi"]}]}
    made = await me.page.request.post(f"{SITE}/api/circles", data=new)
    assert made.ok, await made.text()
    await me.page.goto(f"{SITE}/people")
    await me.page.get_by_text("Our family").locator("visible=true").wait_for()
    await me.film()
    await asyncio.sleep(1.2)
    await me.page.get_by_text("Our family").locator("visible=true").click()
    await me.title("Our family")
    await me.press("Plan our week", 1.5)
    await me.page.get_by_role("button", name="Use this plan").wait_for(timeout=30_000)
    me.mark("plan")
    await asyncio.sleep(1.5)
    await me.press("Use this plan", 1)
    await me.page.wait_for_url("**/calendar**")
    me.mark("calendar")
    await asyncio.sleep(3)
    await me.keep(sound=False)


async def quiet(phone: Phone, seconds: float = 0.7) -> None:
    """Wait until the AI has spoken and then said nothing for a while."""
    await phone.page.evaluate(
        """async (gap) => {
          const { context, all } = window.__sound;
          const meter = context.createAnalyser();
          meter.fftSize = 2048;
          context.createMediaStreamSource(all.stream).connect(meter);
          const wave = new Float32Array(meter.fftSize);
          let spoke = false, last = performance.now();
          while (!spoke || performance.now() - last < gap) {
            meter.getFloatTimeDomainData(wave);
            if (Math.hypot(...wave) / Math.sqrt(wave.length) > 0.008) {
              spoke = true;
              last = performance.now();
            }
            await new Promise((done) => setTimeout(done, 30));
          }
        }""",
        seconds * 1000,
    )


async def main(folder: Path, parts: list[str]) -> None:
    if not os.environ.get("SUPABASE_URL", "").startswith("http://127.0.0.1:"):
        raise SystemExit("Only on a local database: this makes accounts")
    clips = await speech()
    async with async_playwright() as play:
        browser = await play.chromium.launch(
            channel="chrome",
            args=[
                "--autoplay-policy=no-user-gesture-required",
                "--force-device-scale-factor=2",
                "--hide-scrollbars",
            ],
        )
        work = []
        if "setup" in parts:
            work.append(setup(browser, folder))
        if "join" in parts:
            work.append(call(browser, folder, clips, joins=True))
        if "busy" in parts:
            work.append(call(browser, folder, clips, joins=False))
        if "direct" in parts:
            work.append(direct(browser, folder, clips))
        if "tell" in parts:
            work.append(tell(browser, folder, clips))
        if "week" in parts:
            work.append(week(browser, folder))
        for result in await asyncio.gather(*work, return_exceptions=True):
            if result:
                print("FAILED", str(result)[:900])
        for at, context in enumerate(browser.contexts):  # how each window ended
            await context.pages[0].screenshot(path=folder / f"last-{at}.png")
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Film the app")
    parser.add_argument("folder", type=Path)
    parser.add_argument("parts", nargs="*", default=PARTS)
    args = parser.parse_args()
    asyncio.run(main(args.folder / "shots", args.parts))
