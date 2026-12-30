import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { madeUpMe, madeUpSpace } from "./made-up-people.ts";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

const space = madeUpSpace(en);
let told: boolean;
let status: number;
let asked: string[];

beforeEach(() => {
  [asked, status] = [[], 204];
  Object.assign(globalThis, {
    window: { location: { pathname: "/", search: "", origin: "https://example.test" } },
    fetch: async (path: string, how?: { method?: string }) => {
      asked.push(`${how?.method ?? "GET"} ${path}`);
      if (how?.method === "POST") return status === 204 ? new Response(null, { status }) : Response.json({}, { status });
      return Response.json(path === "/api/unused" ? { told } : (space(path) ?? []));
    },
  });
});

const show = async (props: object = {}) => {
  const { UnusedTold } = await import("../components/unused-told.tsx");
  const me = { ...madeUpMe(en), ends_unused: true, ...props };
  return screen(UnusedTold, { me }, en, me);
};

test("whoever wasn't told reads it, and the server hears that they did", async () => {
  told = false;
  assert.equal((await show()).text(), en.unused.told);
  assert.deepEqual(asked, ["GET /api/unused", "POST /api/unused"]);
});

test("it is said once", async () => {
  told = true;
  assert.equal((await show()).text(), "");
  assert.deepEqual(asked, ["GET /api/unused"]);
});

test("nothing is asked or said where no space goes", async () => {
  told = false;
  assert.equal((await show({ ends_unused: false })).text(), "");
  assert.deepEqual(asked, []);
});

test("Settings always says it, but only to whom it is meant", async () => {
  const { KeepSpace } = await import("../components/keep-space.tsx");
  for (const ends_unused of [true, false]) {
    const me = { ...madeUpMe(en), signed_in: true, ends_unused };
    const page = screen(KeepSpace, { me }, en, me);
    assert.ok((await page).text().includes(en.keep.kept));
    assert.equal((await page).text().includes(en.unused.told), ends_unused);
  }
});
