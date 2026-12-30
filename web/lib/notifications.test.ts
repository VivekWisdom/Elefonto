import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import { saysOf, worker } from "./notifications.ts";
import { en } from "./words/en.ts";

type Shown = { title: string; tag: string; body: string; data: { open: string; kind: string } };

/** A browser with our script in it. `screen` has what is on its locked screen, by tag. */
function browser() {
  const heard: Record<string, (event: object) => void> = {};
  const screen = new Map<string, Shown>();
  const registration = {
    update: async () => {},
    showNotification: async (title: string, options: Omit<Shown, "title">) => {
      screen.set(options.tag, { title, ...options });
    },
    getNotifications: async () =>
      [...screen.values()].map((each) => ({ ...each, close: () => screen.delete(each.tag) })),
  };
  const self = {
    addEventListener: (name: string, then: (event: object) => void) => (heard[name] = then),
    registration,
    clients: { matchAll: async () => [] },
  };
  const texts = { en: { lang: "en", someone: "Someone", says: saysOf(en) } };
  runInNewContext(`(${worker})()`, { self, APP: "App", TEXTS: texts, URL });
  return {
    screen,
    async push(kind: string, tag: string, name: string | null = "Kamla", texts?: true) {
      const waits: Promise<unknown>[] = [];
      const sent = { kind, name, language: "en", open: `/${kind}`, tag, texts };
      heard.push({ data: { json: () => sent }, waitUntil: (one: Promise<unknown>) => waits.push(one) });
      await Promise.all(waits);
    },
  };
}

test("someone on the phone with the AI is shown with their name", async () => {
  const { push, screen } = browser();
  await push("on_line", "line:7");
  const shown = screen.get("line:7");
  assert.equal(shown?.title, "Kamla");
  assert.equal(shown?.body, en.notify.onLine);
  assert.equal(shown?.data.open, "/on_line");
});

test("once they rang off, that takes its place", async () => {
  const { push, screen } = browser();
  await push("on_line", "line:7");
  await push("rang", "line:7");
  assert.deepEqual([...screen.values()].map((each) => each.body), [en.notify.rang]);
});

test("an emergency takes it off the screen, and nothing takes the emergency off", async () => {
  const { push, screen } = browser();
  await push("on_line", "line:7");
  await push("on_line", "line:8", "Tara");
  await push("emergency", "call-emergency");
  assert.deepEqual([...screen.keys()], ["line:8", "call-emergency"]);
  await push("rang", "line:7");
  await push("on_line", "line:7");
  assert.equal(screen.get("call-emergency")?.body, en.notify.emergency);
});

test("an emergency takes away that they are free, and nobody else's", async () => {
  const { push, screen } = browser();
  await push("free_now", "timed:1");
  await push("free_now", "timed:2", "Tara");
  await push("emergency", "call-emergency");
  assert.deepEqual([...screen.keys()], ["timed:2", "call-emergency"]);
});

test("someone who is ready can be written to, only if the server says so", async () => {
  const { push, screen } = browser();
  await push("ready", "ready:7");
  assert.equal(screen.get("ready:7")?.body, en.notify.ready);
  await push("ready", "ready:7", "Kamla", true);
  assert.equal(screen.get("ready:7")?.body, en.texts.ready);
});

test("every kind that our server sends has a text", () => {
  const source = readFileSync(new URL("../../backend/src/elefonto/notify.py", import.meta.url), "utf8");
  const kinds = [...source.split("class Kind(StrEnum)")[1].split("@dataclass")[0].matchAll(/ = "(\w+)"/g)];
  const says: Record<string, string> = saysOf(en);
  assert.ok(kinds.length >= 9);
  for (const [, kind] of kinds) assert.ok(says[kind], kind);
});
