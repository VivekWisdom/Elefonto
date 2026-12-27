import assert from "node:assert/strict";
import { test } from "node:test";
import { type Player, PracticeSound, soundOf, wave } from "./sound.ts";
import { BREATH_MS, GRACE_MS } from "./story.ts";

const quiet = () => new Promise((done) => setTimeout(done));

function world(files: Record<string, boolean>, plays: () => Promise<void> = async () => {}) {
  const made: Player[] = [];
  const played: string[] = [];
  const asked: string[] = [];
  const player = () => {
    const one = {
      src: "",
      loop: false,
      muted: false,
      ended: false,
      error: null,
      currentTime: 0,
      play() {
        played.push(one.src);
        return plays();
      },
      pause: () => played.push("pause"),
    } as unknown as Player;
    made.push(one);
    return one;
  };
  const sound = new PracticeSound({
    player,
    fetch: async (address) => {
      asked.push(address);
      if (!(address in files)) throw new Error("offline");
      return new Response("sound", { status: files[address] ? 200 : 404 });
    },
    address: () => "blob:it",
  });
  return { sound, made, played, asked };
}

const OPENING = soundOf("hi", "opening");

test("one player does it all, started by the press", () => {
  const { sound, made, played } = world({});
  sound.ring();
  assert.equal(played.length, 1);
  assert.ok(made[0].loop);
  sound.ring();
  assert.equal(made.length, 1);
});

test("a line plays after a breath, and is over when its sound is", async () => {
  const { sound, made, asked } = world({ [OPENING]: true });
  sound.ring();
  sound.fetch("hi", ["opening"]);
  sound.fetch("hi", ["opening"]);
  assert.deepEqual(asked, ["/practice/hi/opening.mp3"]);
  await quiet();
  assert.equal(sound.follow("hi", "opening", 0, 1), "waiting");
  assert.equal(sound.follow("hi", "opening", BREATH_MS, 1), "playing");
  assert.ok(!made[0].loop);
  (made[0] as { ended: boolean }).ended = true;
  assert.equal(sound.follow("hi", "opening", 2_000, 1), "over");
});

test("a line whose sound is missing, broken or late is read instead", async () => {
  for (const files of [{ [OPENING]: false }, {}]) {
    const { sound } = world(files as Record<string, boolean>);
    sound.ring();
    sound.fetch("hi", ["opening"]);
    await quiet();
    assert.equal(sound.follow("hi", "opening", BREATH_MS, 1), "nothing");
  }
  const { sound } = world({});
  sound.ring();
  assert.equal(sound.follow("hi", "opening", 0, 1), "nothing"); // never asked for
  const slow = new PracticeSound({ player: () => world({}).made[0], fetch: () => new Promise(() => {}), address: () => "" });
  slow.fetch("hi", ["opening"]);
  assert.equal(slow.follow("hi", "opening", BREATH_MS + GRACE_MS, 1), "waiting");
  assert.equal(slow.follow("hi", "opening", BREATH_MS + GRACE_MS + 1, 1), "nothing");
});

test("a browser that refuses to play is noticed, and one more press helps", async () => {
  let refuses = true;
  const no = Object.assign(new Error("no"), { name: "NotAllowedError" });
  const { sound } = world({ [OPENING]: true }, async () => {
    if (refuses) throw no;
  });
  sound.ring();
  await quiet();
  assert.ok(sound.refused);
  refuses = false;
  sound.allow();
  await quiet();
  assert.ok(!sound.refused);
});

test("stopping one line for the next is no refusal", async () => {
  const stopped = Object.assign(new Error("stopped"), { name: "AbortError" });
  const { sound } = world({ [OPENING]: true }, async () => {
    throw stopped;
  });
  sound.ring();
  await quiet();
  assert.ok(!sound.refused);
});

test("a hidden page is silent, and goes on in the same line", async () => {
  const { sound, played } = world({ [OPENING]: true });
  sound.ring();
  sound.fetch("hi", ["opening"]);
  await quiet();
  sound.follow("hi", "opening", 0, 1);
  sound.follow("hi", "opening", BREATH_MS, 1);
  played.length = 0;
  sound.pause();
  sound.pause();
  sound.resume();
  sound.resume();
  assert.deepEqual(played, ["pause", "blob:it"]);
  assert.equal(sound.follow("hi", "opening", BREATH_MS + 100, 1), "playing");
});

test("the ringing is a sound file of its own length", async () => {
  const bytes = new DataView(await wave(0.5, () => 0.1).arrayBuffer());
  assert.equal(bytes.byteLength, 44 + 2 * 4_000);
  assert.equal(bytes.getUint32(40, true), 8_000);
});
