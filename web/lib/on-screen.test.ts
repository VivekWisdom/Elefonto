import "./testing/screen.ts"; // reads our components, which are TypeScript with JSX
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { beforeEach, mock, test } from "node:test";
import { type LogoState, type Pose, pose, still } from "./logo-motion.ts";
import { pauseOffScreen } from "./on-screen.ts";

/** Only the hooks that the logo uses. An effect starts again when what it depends on has changed. */
const react = `
  const kept = (first) => globalThis.logoHooks.kept(first);
  const same = (a, b) => a && a.length === b.length && a.every((one, at) => Object.is(one, b[at]));
  export const useId = () => "id";
  export const useRef = (first) => kept(() => ({ current: first }));
  export const useState = (first) => {
    const at = kept(() => ({ now: typeof first === "function" ? first() : first }));
    return [at.now, (to) => { at.now = to; globalThis.logoHooks.stale = true; }];
  };
  export const useCallback = (made, on) => {
    const at = kept(() => ({}));
    if (!same(at.on, on)) Object.assign(at, { made, on });
    return at.made;
  };
  export const useLayoutEffect = (run, on) => {
    const at = kept(() => ({}));
    if (same(at.on, on)) return;
    at.on = on;
    globalThis.logoHooks.due.push(() => { at.end?.(); at.end = run(); });
  };`;
registerHooks({
  resolve: (name, context, next) =>
    name === "react" && context.parentURL?.includes("/components/logo/")
      ? { url: `data:text/javascript,${encodeURIComponent(react)}`, shortCircuit: true }
      : next(name, context),
});
const { useLogoMotion } = await import(new URL("../components/logo/use-logo-motion.ts", import.meta.url).href);
const { LogoMark } = await import(new URL("../components/logo/logo-mark.tsx", import.meta.url).href);
const { OpeningWordmark } = await import(new URL("../components/logo/opening-wordmark.tsx", import.meta.url).href);

/** A browser with 60 frames a second, in which nothing happens by itself. */
let clock = 0;
let passed = 0; // frames
let late = 1; // timers are looked at only every so many frames
let frames = new Map<number, (now: number) => void>();
let watches: { box: unknown; tell: (on: boolean) => void; ended: boolean }[] = [];
let less = { matches: false, changed: new Set<() => void>() };

beforeEach(() => {
  clock = 1000;
  late = 1;
  mock.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  mock.method(performance, "now", () => clock);
  frames = new Map();
  watches = [];
  less = { matches: false, changed: new Set() };
});

let id = 0;
Object.assign(globalThis, {
  requestAnimationFrame: (run: (now: number) => void) => (frames.set(++id, run), id),
  cancelAnimationFrame: (one: number) => frames.delete(one),
  IntersectionObserver: class {
    watch: (typeof watches)[number];
    constructor(tell: (news: { isIntersecting: boolean }[]) => void) {
      this.watch = { box: null, tell: (on) => tell([{ isIntersecting: on }]), ended: false };
      watches.push(this.watch);
    }
    observe(box: unknown) {
      this.watch.box = box;
    }
    disconnect() {
      this.watch.ended = true;
    }
  },
  window: {
    matchMedia: () => ({
      get matches() {
        return less.matches;
      },
      addEventListener: (_: string, run: () => void) => less.changed.add(run),
      removeEventListener: (_: string, run: () => void) => less.changed.delete(run),
    }),
  },
});

/** Lets time pass, and returns how many frames were asked for. */
function pass(seconds: number) {
  let drawn = 0;
  for (let n = 0; n < Math.round(seconds * 60); n++) {
    clock += 1000 / 60;
    if (++passed % late === 0) mock.timers.tick((late * 1000) / 60);
    const now = [...frames.values()];
    frames.clear();
    drawn += now.length;
    for (const run of now) run(clock);
  }
  return drawn;
}
/** What the browser says about every drawing that is still there. */
const seen = (on: boolean) => watches.filter((one) => !one.ended).forEach((one) => one.tell(on));

type Props = Record<string, unknown>;
type Drawing = { props: { ref: { current: unknown }; onPointerEnter?: () => void } };

/** Puts one logo on the page. `parts` holds what has been set on each part of the drawing. */
function show(logo: (props: Props) => Drawing, props: Props = {}) {
  const parts: Record<string, Record<string, string>> = {};
  const part = (name: string) => ({
    dataset: { part: name },
    setAttribute: (key: string, value: string) => ((parts[name] ??= {})[key] = value),
  });
  const svg = {
    classList: { remove: () => {} },
    querySelectorAll: (which: string) =>
      which === "[data-part]" ? Object.keys(still("calm")).map(part) : [part(which)],
  };
  const slots: { end?: () => void }[] = [];
  let drawn: Drawing;
  const draw = (now: Props) => {
    const hooks = { due: [] as (() => void)[], stale: true, kept: (first: () => object) => first() };
    Object.assign(globalThis, { logoHooks: hooks });
    while (hooks.stale) {
      let at = 0;
      hooks.stale = false;
      hooks.kept = (first) => (slots[at++] ??= first());
      drawn = logo(now);
    }
    drawn.props.ref.current = svg;
    for (const run of hooks.due) run();
  };
  draw(props);
  return {
    parts,
    draw,
    point: () => drawn.props.onPointerEnter?.(),
    gone: () => slots.forEach((one) => one.end?.()),
  };
}

const text = (now: Pose) =>
  Object.fromEntries(
    Object.entries(now).map(([name, set]) => [
      name,
      Object.fromEntries(Object.entries(set).map(([key, value]) => [key, String(value)])),
    ]),
  );
const copy = (parts: object) => structuredClone(parts);

test("off the screen nothing runs, and the same drawing is told when it is back", () => {
  const logo = show(LogoMark, { state: "ringing" });
  seen(true);
  assert.equal(pass(1), 60);
  seen(false);
  const waiting = copy(logo.parts);
  assert.equal(pass(10), 0);
  assert.deepEqual(logo.parts, waiting);
  seen(true);
  assert.equal(pass(1), 60);
  assert.notDeepEqual(logo.parts, waiting);
});

test("back on the screen it goes on from the same pose, however long it was away", () => {
  const stayed = show(LogoMark, { state: "ringing" });
  pass(1.5);
  const wanted = copy(stayed.parts);
  stayed.gone();

  const went = show(LogoMark, { state: "ringing" });
  pass(1);
  const waiting = copy(went.parts);
  clock += 10; // the browser tells it between two frames
  seen(false);
  pass(7.3);
  seen(true);
  pass(1 / 60);
  assert.deepEqual(went.parts, waiting, "the first frame shows the pose it stopped at");
  pass(0.5);
  assert.deepEqual(went.parts, wanted, "and then it is where it would be without the wait");
});

test("the opening waits off the screen too, and then plays to its end", () => {
  const logo = show(OpeningWordmark);
  pass(1);
  seen(false);
  const waiting = copy(logo.parts);
  pass(5);
  assert.deepEqual(logo.parts, waiting);
  seen(true);
  assert.ok(pass(5) > 60, "it still had more than a second to play");
  assert.equal(pass(1), 0, "and then it is finished");
});

test("waiting isn't finished: pointing at the opening then doesn't start it again", () => {
  const logo = show(OpeningWordmark);
  pass(1);
  const at = copy(logo.parts);
  seen(false);
  logo.point();
  assert.equal(frames.size, 0);
  seen(true);
  pass(1 / 60);
  assert.deepEqual(logo.parts, at, "the opening goes on where it was");
});

test("after a wait and its end, pointing at it swings the thread again, once", () => {
  const logo = show(OpeningWordmark);
  pass(1);
  seen(false);
  pass(5);
  seen(true);
  pass(5);
  const finished = copy(logo.parts);
  logo.point();
  pass(0.1);
  assert.notDeepEqual(logo.parts, finished);
  logo.point(); // while it plays, nothing starts a second time
  assert.equal(frames.size, 1);
  pass(5);
  assert.deepEqual(logo.parts, finished);
  assert.equal(frames.size, 0);
});

test("the wave on Today still ends by itself", () => {
  const logo = show(LogoMark, { state: "welcome" });
  pass(9);
  assert.equal(frames.size, 0);
  assert.deepEqual(logo.parts, text(still("welcome")));
  seen(false);
  seen(true);
  assert.equal(frames.size, 0, "coming back doesn't start it again");
});

test("with less motion only the resting pose shows, on the screen, off it and back again", () => {
  less.matches = true;
  for (const state of ["calm", "join", "together"] as LogoState[]) {
    const logo = show(LogoMark, { state, left: 0.4 });
    const resting = text(still(state, 0.4));
    assert.deepEqual(logo.parts, resting);
    seen(false);
    seen(true);
    assert.equal(pass(1), 0);
    assert.deepEqual(logo.parts, resting);
  }
});

test("someone who asks for less motion while it waits finds it at rest", () => {
  const logo = show(LogoMark, { state: "ringing" });
  pass(1);
  seen(false);
  less.matches = true;
  less.changed.forEach((run) => run());
  seen(true);
  assert.equal(pass(1), 0);
  assert.deepEqual(logo.parts, text(still("ringing")));
});

test("a new state off the screen waits as well, and the time to join glides on", () => {
  const logo = show(LogoMark, { state: "ringing" });
  pass(1);
  seen(false);
  logo.draw({ state: "join", left: 1 });
  seen(false);
  assert.equal(pass(3), 0);
  seen(true);
  pass(1);
  const full = Number(logo.parts.earLevel.y);
  logo.draw({ state: "join", left: 0.5 });
  pass(1 / 60);
  const first = Number(logo.parts.earLevel.y);
  pass(3);
  const last = Number(logo.parts.earLevel.y);
  assert.ok(full < first && first < last && last - first > 10, `${full} ${first} ${last}`);
});

const STATES: LogoState[] = ["calm", "ringing", "hello", "join", "company", "together", "goodbye", "welcome"];

test("a calm logo shows what it would at the full rate, and rests between two blinks", () => {
  for (const before of STATES) {
    for (late of [1, 3]) {
      const seconds = late === 3 && (before === "calm" || before === "together") ? 65 : 6;
      const logo = show(LogoMark, { state: before });
      if (before !== "calm") pass(1); // it is calm already, so nothing begins again
      logo.draw({ state: "calm" });
      pass(1 / 60);
      const start = clock;
      let drawn = 0;
      for (let n = 0; n < seconds * 60; n++) {
        drawn += pass(1 / 60);
        const now = pose("calm", before, (clock - start) / 1000);
        assert.deepEqual(logo.parts, text(now), `${before}, frame ${n}`);
      }
      // 12 frames for each blink, a few before it, and all of them while he comes back.
      const blinks = Math.floor(seconds / 2.7);
      const [least, most] = [12 * blinks, 20 * (blinks + 1) + (before === "together" ? 120 : 0)];
      assert.ok(drawn >= least && drawn <= most, `${drawn} frames in ${seconds} seconds after ${before}`);
      logo.gone();
    }
  }
});

test("off the screen and after it is gone nobody wakes a resting logo", () => {
  const logo = show(LogoMark);
  pass(1);
  assert.equal(frames.size, 0, "it rests");
  seen(false);
  assert.equal(pass(10), 0);
  seen(true);
  pass(1);
  assert.equal(frames.size, 0, "it rests again");
  logo.gone();
  assert.equal(pass(10), 0);
});

test("a rest that is cut short off the screen has the next blink at its usual time", () => {
  const logo = show(LogoMark);
  pass(2);
  seen(false);
  pass(7);
  seen(true);
  let waited = 0;
  for (; logo.parts.eye.ry === "3.2" && waited < 200; waited++) pass(1 / 60);
  assert.ok(waited >= 29 && waited <= 33, `${waited} frames for the half second that was left`);
});

test("in the middle of a blink it waits with the eye as it is", () => {
  const logo = show(LogoMark);
  pass(2.55); // it is closing
  const waiting = copy(logo.parts);
  assert.notDeepEqual(waiting, text(still("calm")));
  clock += 10;
  seen(false);
  pass(3);
  seen(true);
  pass(1 / 60);
  assert.deepEqual(logo.parts, waiting);
});

test("a new state or less motion ends a rest at once", () => {
  const logo = show(LogoMark);
  pass(1);
  logo.draw({ state: "ringing" });
  assert.equal(pass(1), 60);
  logo.draw({ state: "calm" });
  pass(1);
  less.matches = true;
  less.changed.forEach((run) => run());
  assert.equal(pass(10), 0);
  assert.deepEqual(logo.parts, text(still("calm")));
});

test("a rest isn't the end: playing it again then starts nothing", () => {
  const seconds: number[] = [];
  const frame = (_: unknown, now: number) => (seconds.push(now), now < 1 ? 1 - now : false);
  const rest = () => {};
  const root = { current: null };
  let play: (from: number) => void;
  show(() => {
    play = useLogoMotion(root, frame, rest);
    return { props: { ref: root } };
  });
  pass(0.5);
  play!(0.2);
  assert.equal(frames.size, 0);
  pass(1);
  assert.ok(seconds.at(-1)! >= 1 && !seconds.includes(0.2));
  play!(0.2);
  pass(1 / 60);
  assert.equal(seconds.at(-1), 0.2, "once it has ended it plays again");
});

test("a logo that leaves the page leaves nothing behind", () => {
  const logo = show(LogoMark);
  logo.draw({ state: "ringing" });
  assert.deepEqual(watches.map((one) => one.ended), [true, false], "one watch for each logo");
  logo.gone();
  assert.ok(watches.every((one) => one.ended));
  assert.deepEqual([frames.size, less.changed.size], [0, 0]);
});

test("what the style sheet moves stands still off the screen, and no longer once it is gone", () => {
  const whole = {};
  const [ring, steam] = [{ style: {} }, { style: {}, ownerSVGElement: whole }] as unknown as SVGElement[];
  const end = pauseOffScreen(ring)!;
  pauseOffScreen(steam);
  assert.deepEqual(watches.map((one) => one.box), [ring, whole]);
  seen(false);
  assert.deepEqual([ring, steam].map((one) => one.style.animationPlayState), ["paused", "paused"]);
  seen(true);
  assert.deepEqual([ring, steam].map((one) => one.style.animationPlayState), ["", ""]);
  end();
  assert.deepEqual(watches.map((one) => one.ended), [true, false]);
});

test("each thing on the landing page that moves for ever is paused off the screen", () => {
  const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  // The hum of the string runs only while the example is playing, and she moves only while she speaks.
  const endless = [...read("app/globals.css").matchAll(/^ {2}\.([^{]+) \{\n    animation: [^;]*\binfinite\b/gm)]
    .map((found) => found[1])
    .filter((name) => !name.includes("data-playing") && name !== "speaks");
  assert.deepEqual(endless, ["rain", "press", "steam"]);
  const pictures = read("components/landing/answers.tsx") + read("components/landing/story-picture.tsx") + read("components/mammi.tsx");
  for (const name of endless) {
    const used = [...pictures.matchAll(new RegExp(`<\\w+ ([^>]*)className="${name}\\b`, "g"))];
    assert.deepEqual(used.map((found) => found[1]), ["ref={pauseOffScreen} "], name);
  }
});
