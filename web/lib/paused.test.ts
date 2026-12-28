import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { AGREED, madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** What the owner has switched off can't be started anew, and what is there stays. */

const space = madeUpSpace(en);
let answers: Record<string, unknown> = {};

beforeEach(() => {
  answers = {};
  Object.assign(globalThis, {
    window: { location: { pathname: "/settings", search: "", origin: "https://example.test" } },
    fetch: async (path: string) => {
      const plain = path.split("?")[0];
      return Response.json(plain in answers ? answers[plain] : (space(plain) ?? []));
    },
  });
});

const keepWords = async (paused: boolean, keep: string | null, any_saved = false) => {
  const { KeepWords } = await import("../components/keep-words.tsx");
  answers["/api/words"] = { keep, any_saved, endless: false };
  return screen(KeepWords, { paused }, en);
};

test("while writing down is switched off, someone new isn't offered it", async () => {
  assert.equal((await keepWords(true, null)).text(), "");
  assert.ok((await keepWords(false, null)).text().includes(en.kept.title));
});

test("someone who chose it reads that nothing new is saved, also while it is shut", async () => {
  for (const [keep, any_saved] of [["year", true], ["year", false], [null, true]] as const) {
    const shown = await keepWords(true, keep, any_saved);
    assert.ok(shown.all("summary")[0].text.includes(en.kept.paused));
    assert.ok(!shown.text().includes(en.kept.about) && !shown.text().includes(en.kept.onlyNew));
  }
  assert.ok(!(await keepWords(false, "year", true)).text().includes(en.kept.paused));
});

test("what they have can still be downloaded and deleted, and the choice ended", async () => {
  for (const keep of [null, "year"]) {
    const shown = await keepWords(true, keep, true);
    assert.ok(shown.all("button").some((one) => one.text === en.kept.remove));
    assert.ok(shown.all("a").some((one) => one.text === en.kept.download));
    // Someone who ended it can't begin again now, so nothing offers it.
    assert.equal(shown.all("label").some((one) => one.text === en.kept.off), keep !== null);
  }
});

const messages = async (paused: string[], sent: object[]) => {
  const { VoiceMessage } = await import("../components/voice-message.tsx");
  const styles = [{ style: "warm", recorded: true }];
  answers["/api/me"] = { ...madeUpMe(en), can_send_messages: true, paused, styles };
  answers[`/api/people/${AGREED}/messages`] = sent;
  const person = space(`/api/people/${AGREED}`);
  return screen(VoiceMessage, { person: { ...(person as object), cannot_ring: null } }, en);
};
const old = {
  id: "m1", wrote: "Laddoos tomorrow", says: "Laddoos tomorrow", language: "hi", in_voice: true,
  created_at: "2026-12-12T10:00:00Z", opened_at: null, answer: null, answer_shown: null, urgent: false,
};

test("messages in one's own voice: none can be made, and the old ones are still there", async () => {
  assert.ok((await messages([], [])).all("textarea").length > 0);
  assert.equal((await messages(["own_voice"], [])).text(), "");
  const shown = await messages(["own_voice"], [old]);
  assert.equal(shown.all("textarea").length, 0);
  assert.ok(shown.text().includes(old.wrote));
});

test("the chat: no new text can be written, and it can still be read", async () => {
  const { ChatBelow } = await import("../components/chat.tsx");
  const person = { ...(space(`/api/people/${AGREED}`) as object), cannot_ring: null };
  const entries = [{ kind: "message", at: old.created_at, text: old.wrote, opened: true, ...old }];
  answers[`/api/people/${AGREED}/chat`] = { entries, more: false };
  for (const paused of [[], ["chat"]]) {
    Object.assign(globalThis, { testMe: { ...madeUpMe(en), paused } });
    const shown = await screen(ChatBelow, { on: true, person, version: "", onRemoved: () => null }, en);
    assert.equal(shown.all("textarea").length, paused.length ? 0 : 1);
    assert.ok(shown.text().includes(old.wrote));
  }
  Object.assign(globalThis, { testMe: null });
});
