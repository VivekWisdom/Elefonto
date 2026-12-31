import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import { screen } from "./testing/screen.ts";
import { en } from "./words/en.ts";

/** What the page of a call tells the server when nobody picked up, so that their phone can say who called. */

const CALL = { id: "7b0c", host_key: "made-up-key" };
let sent: { path: string; init: RequestInit }[] = [];
let shown: Awaited<ReturnType<typeof screen>> | null = null;
const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

beforeEach(() => {
  sent = [];
  Object.assign(globalThis, {
    window: Object.assign(new EventTarget(), { location: { hash: "", pathname: "/ring", search: "" } }),
    fetch: async (path: string, init: RequestInit) => (sent.push({ path, init }), new Response(null, { status: 204 })),
  });
});
afterEach(async () => {
  await shown?.leave();
  shown = null;
});

async function open(props: { call: typeof CALL | null; waits: boolean; ringsMs: number }) {
  const { useRangOut } = await import("../app/ring/own-call.ts");
  const Page = (now: typeof props) => (useRangOut(now.call, now.waits, now.ringsMs), null);
  shown = await screen(Page, props, en);
}

test("once their phone has stopped ringing the server hears of it, one time", async () => {
  await open({ call: CALL, waits: true, ringsMs: 550 });
  assert.equal(sent.length, 0);
  await wait(650);
  window.dispatchEvent(new Event("pagehide"));
  assert.equal(sent.length, 1);
  assert.equal(sent[0]!.path, "/api/calls/7b0c/rang-out");
  assert.deepEqual(sent[0]!.init, { method: "POST", headers: { "X-Host-Key": "made-up-key" }, keepalive: true });
});

test("whoever closes the page before that says so too", async () => {
  await open({ call: CALL, waits: true, ringsMs: 60_000 });
  await wait(550);
  window.dispatchEvent(new Event("pagehide"));
  assert.equal(sent.length, 1);
});

test("nothing is said once somebody has come, or if no phone rang", async () => {
  await open({ call: CALL, waits: false, ringsMs: 510 });
  await wait(600);
  window.dispatchEvent(new Event("pagehide"));
  await shown!.leave();
  await open({ call: null, waits: true, ringsMs: 510 });
  await wait(600);
  window.dispatchEvent(new Event("pagehide"));
  assert.equal(sent.length, 0);
});

test("a caller who closes the page hangs up, and the request outlives the page", async () => {
  const { endAsPageCloses } = await import("./direct.ts");
  endAsPageCloses("7b0c");
  assert.deepEqual(sent, [{ path: "/api/direct/7b0c/end", init: { method: "POST", keepalive: true } }]);
});
