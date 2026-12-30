import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { ApiError, whyFull } from "../api.ts";
import { ALL_LANGUAGES } from "../languages.ts";
import { screen } from "../testing/screen.ts";
import { bn } from "../words/bn.ts";
import { en } from "../words/en.ts";
import { asFull, insteadOfLive } from "./instead.ts";

const web = new URL("../../", import.meta.url);
const read = (path: string) => readFileSync(new URL(path, web), "utf8").replace(/\s+/g, " ");
const { TryIt } = (await import("../../components/try-it.tsx")) as { TryIt: unknown };

type Reply = (path?: unknown, init?: RequestInit) => Promise<Response>;
async function opened(reply: Reply, path = "/", props = { to: "/", main: false }) {
  const before = [globalThis.fetch, globalThis.window] as const;
  Object.assign(globalThis, { fetch: reply, window: { location: { hash: "", assign: () => null } } });
  const page = await screen(TryIt, props, en, null, path);
  await page.press(en.welcome.open);
  await new Promise((done) => setTimeout(done, 10));
  Object.assign(globalThis, { fetch: before[0], window: before[1] });
  return page;
}
const refuse = (detail: string) => async () => Response.json({ detail }, { status: 429 });

test("someone who gets no space goes straight to the recorded call, without an error", async () => {
  for (const why of ["everyone_limit", "network_limit", "busy"]) {
    const page = await opened(refuse(why));
    assert.deepEqual(page.went, [`/try?full=${why}`]);
    assert.ok(!page.text().includes(en.limits.busy));
  }
});

test("already there, they are told in plain words", async () => {
  const page = await opened(refuse("everyone_limit"), "/try");
  assert.deepEqual(page.went, []);
  assert.ok(page.text().includes(en.limits.everyone_limit));
});

test("when the API doesn't answer, it says so and can be pressed again", async () => {
  const page = await opened(async () => {
    throw new TypeError("offline");
  });
  assert.ok(page.text().includes(en.welcome.failed));
  assert.ok(page.all("button").some((button) => button.text === en.welcome.open && !button.props.disabled));
});

test("the recorded call is the main button wherever a stranger can open a space, and comes first", async () => {
  const { TryMammi } = (await import("../../components/try-link.tsx")) as { TryMammi: unknown };
  const button = (await screen(TryMammi, {}, en)).all("a")[0];
  assert.equal(button.props.href, "/try");
  assert.match(String(button.props.className), /bg-accent/);
  assert.equal(button.text, `${en.practice.title("Mammi")}${en.practice.noAccount}`);
  assert.equal(button.text, "Call Mammi, a made-up mumNo account needed."); // it must never promise a real call

  const start = (await opened(refuse("busy"))).all("button")[0];
  assert.doesNotMatch(String(start.props.className), /bg-accent/);
  for (const page of ["components/landing/landing.tsx", "components/welcome.tsx", "app/tour/tour-screen.tsx", "app/guide/guide-screen.tsx"]) {
    const [before, after] = read(page).split("<TryIt ");
    assert.match(before, /<TryMammi /, page);
    assert.ok(after && !after.includes("<TryMammi"), page);
  }
  assert.match(read("app/try/try-screen.tsx"), /<TryIt to="\/" main \/>/); // after the call
});

test("whoever opens a space after the call isn't shown it again", async () => {
  for (const main of [true, false]) {
    const sent: string[] = [];
    const reply = async (path?: unknown, init?: RequestInit) => {
      sent.push(`${init?.method} ${path} ${init?.body ?? ""}`.trim());
      return new Response(null, { status: 204 });
    };
    await opened(reply, "/try", { to: "/", main });
    const later = 'PUT /api/me/setup {"step":"kept"}';
    assert.deepEqual(sent, main ? ["POST /api/visit", later] : ["POST /api/visit"]);
  }
});

test("each refusal of a call is known, and an unknown one counts as busy", () => {
  for (const why of ["busy", "visitor_limit", "network_limit", "everyone_limit", "day_limit"]) {
    assert.equal(whyFull(new ApiError(429, why)), why);
  }
  assert.equal(whyFull(new ApiError(429, "something new")), "busy");
  assert.equal(whyFull(new ApiError(500, "busy")), null);
  assert.equal(whyFull(new TypeError("offline")), null);
  assert.equal(asFull("<b>"), undefined);
  assert.equal(insteadOfLive("busy", "ta"), "/try?full=busy&in=ta");
});

test("a refused call to the practice person becomes the recorded one", () => {
  assert.match(read("app/ring/ring-screen.tsx"), /const why = whyFull\(reason\); if \(why && person\.is_practice\) return goTo\("recorded", why\);/);
  assert.match(read("app/call/call-screen.tsx"), /if \(practice\) return router\.replace\(insteadOfLive\(asFull\(detail\) \?\? "busy", language\)\);/);
});

test("whoever is turned away anywhere else finds it too", () => {
  for (const page of ["components/load-failed.tsx", "app/ring/ring-screen.tsx", "app/call/call-screen.tsx"]) {
    assert.match(read(page), /<TryLink/, page);
  }
});

test("the recorded call asks nobody for anything", () => {
  const files = [
    "components/practice/practice-call.tsx",
    "components/practice/picture.tsx",
    "components/mammi.tsx",
    ...readdirSync(new URL(".", import.meta.url)).filter((name) => /(?<!\.test)\.ts$/.test(name)).map((name) => `lib/practice/${name}`),
  ];
  for (const file of files) assert.doesNotMatch(read(file), /getUserMedia|livekit|"\/api|`\/api|\bapi\(|localStorage|document\.cookie/i, file);
});

test("it always says that Mammi is played by an AI, also when she answers live", () => {
  const call = read("components/practice/practice-call.tsx");
  assert.match(call, /<p className="[^"]*"> \{p\.label\(them\)\} <\/p>/);
  assert.equal(call.split("p.label(them)").length, 2);
  assert.match(read("app/ring/ring-screen.tsx"), /\{way === "live" && \( <p className="[^"]*"> \{words\.practice\.label\(name\)\} <\/p>/);
  assert.match(en.practice.label("Mammi"), /Made up.*played by an AI/);
  assert.match(bn.practice.label("মা"), /AI/);
  for (const language of ALL_LANGUAGES.filter((one) => one !== "en" && one !== "bn")) {
    assert.match(JSON.parse(read(`lib/words/more/${language}.json`))["practice.label"], /AI/, language);
  }
});

test("the main button says in every language that a mother is meant and that she is made up", () => {
  // "Try a call with Mammi" left people asking who Mammi is.
  const says = {
    hi: /काल्पनिक \{0\}/, mr: /काल्पनिक \{0\}/, gu: /કાલ્પનિક \{0\}/, pa: /ਕਾਲਪਨਿਕ \{0\}/, od: /କାଳ୍ପନିକ ମା/,
    ta: /கற்பனை அம்மா/, te: /కల్పిత అమ్మ/, kn: /ಕಾಲ್ಪನಿಕ ಅಮ್ಮ/, ml: /സാങ്കൽപ്പിക അമ്മ/,
  };
  assert.equal(en.practice.title("Mammi"), "Call Mammi, a made-up mum");
  assert.match(bn.practice.title("মাম্মি"), /^কাল্পনিক মা মাম্মি/);
  for (const [language, made] of Object.entries(says)) {
    assert.match(JSON.parse(read(`lib/words/more/${language}.json`))["practice.title"], made, language);
  }
});

test("the microphone is asked for only with Join when an AI plays her", () => {
  const ring = read("app/ring/ring-screen.tsx");
  assert.match(ring, /if \(way !== "live"\) await allowMicrophone\(\);/);
  assert.match(ring, /if \(join && \(call\.actor \|\| foundFor !== null\)\) \{ const allowed = await allowMicrophone\(\)/);
  assert.match(ring, /way === "live" && \{ actor: true \}/);
  assert.match(ring, /chosenWay === "live" && !me\?\.mammi_can_answer/);
});
