import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import app from "../../app.config.json" with { type: "json" };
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
    const shown = await screen(ChatBelow, { on: true, person, version: "", onRemoved: () => null }, en, { ...madeUpMe(en), paused });
    assert.equal(shown.all("textarea").length, paused.length ? 0 : 1);
    assert.ok(shown.text().includes(old.wrote));
  }
});

const me = (paused: string[]) => ({ ...madeUpMe(en), can_keep_words: true, paused });

test("nobody is told that chats are written down while they aren't", async () => {
  const { AskFirst } = await import("../components/ask-first.tsx");
  const { messageAsking } = await import("./to-them.ts");
  answers["/api/words"] = { keep: "year", any_saved: true, endless: false };
  const person = space(`/api/people/${AGREED}`) as { language: "hi"; name: string; is_adult: boolean };
  const says = (written: boolean) => messageAsking(person.language, person.name, person.is_adult, app.name, written);
  assert.notEqual(says(true), says(false));
  for (const paused of [[], ["words"]]) {
    answers["/api/me"] = me(paused);
    const shown = await screen(AskFirst, { person, onDone: () => null }, en);
    assert.ok(shown.text().includes(says(!paused.length)));
  }
});

test("setup and the guide say what is kept, also while it is paused", async () => {
  const { Kept } = await import("../app/setup/short-steps.tsx");
  const { Picture } = await import("../app/guide/pictures.tsx");
  const [none, some] = [en.setupKept.recordings, en.kept.recordings];
  const cases = [
    [[], null, false, some], // it can be chosen
    [["words"], null, false, none], // it can't, and there is nothing
    [["words"], null, true, some], // old words are still there
    [["words"], "year", false, some],
  ] as const;
  for (const [paused, keep, any_saved, text] of cases) {
    answers["/api/words"] = { keep, any_saved, endless: false };
    const mine = me([...paused]);
    for (const shown of [
      await screen(Kept, { me: mine, next: () => null }, en, mine),
      await screen(Picture, { of: "secret", them: "Kamla" }, en, mine),
    ]) {
      assert.ok(shown.text().includes(text), text);
      assert.ok(!shown.text().includes(text === none ? some : none));
    }
  }
});

test("a number saved for the shared line still shows while that is off, and can be removed", async () => {
  const { AiCalls } = await import("../app/(app)/people/[id]/ai-calls.tsx");
  const person = { ...(space(`/api/people/${AGREED}`) as object), phone_ending: "1234" };
  answers[`/api/people/${AGREED}/timed-calls`] = { on: false, cannot: null, calls: [], words: [], noticed: null };
  const draw = async (who: object, paused: string[]) => {
    const me = { ...madeUpMe(en), has_line: true, paused };
    const shown = await screen(AiCalls, { person: who, onChange: () => null }, en, me);
    await shown.settle();
    return shown;
  };
  const shown = await draw(person, ["shared_line"]);
  assert.ok(shown.text().includes(en.line.ending("1234")));
  for (const each of [en.line.change, en.line.forget]) {
    assert.ok(shown.all("button").some((one) => one.text === each), each);
  }
  assert.ok(!shown.text().includes(en.line.about)); // the AI doesn't answer there now
  assert.equal((await draw({ ...person, phone_ending: null }, ["shared_line"])).text(), "");
  assert.ok((await draw({ ...person, phone_ending: null }, [])).text().includes(en.line.about));
});
