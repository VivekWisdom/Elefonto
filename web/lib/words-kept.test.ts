import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

const space = madeUpSpace(en);
let choice: object;
let sent: unknown[];

beforeEach(() => {
  sent = [];
  Object.assign(globalThis, {
    window: { location: { pathname: "/", search: "", origin: "https://example.test" } },
    fetch: async (path: string, asked?: { method?: string; body?: string }) => {
      if (asked?.method === "PUT") {
        sent.push(JSON.parse(asked.body ?? "null"));
        return new Response(null, { status: 204 });
      }
      return Response.json(path === "/api/words" ? choice : (space(path) ?? []));
    },
  });
});

const show = async (props: object = {}) => {
  const { WordsKept } = await import("../components/words-kept.tsx");
  const me = { ...madeUpMe(en), can_keep_words: true, paused: [], ...props };
  return screen(WordsKept, { me, always: "always" in props }, en, me);
};

test("a new account reads it, and only then the words of chats are kept", async () => {
  choice = { keep: null, undecided: true, any_saved: false, endless: false };
  const shown = await show();
  assert.deepEqual(sent, [{ keep: "30_days" }]);
  assert.ok(shown.text().includes(en.kept.words) && shown.text().includes(en.kept.dont));
});

test("nothing is said or changed for who chose already, a visitor, or while it is paused", async () => {
  for (const [keep, undecided, props] of [
    [null, false, {}],
    ["30_days", false, {}],
    ["year", false, { always: true }],
    [null, true, { can_keep_words: false }],
    [null, true, { paused: ["words"] }],
  ] as const) {
    choice = { keep, undecided, any_saved: false, endless: false };
    assert.equal((await show(props)).text(), "");
  }
  assert.deepEqual(sent, []);
});

test("setup says it again to who comes back to that step", async () => {
  choice = { keep: "30_days", undecided: false, any_saved: false, endless: false };
  assert.ok((await show({ always: true })).text().includes(en.kept.words));
  assert.deepEqual(sent, []);
});
