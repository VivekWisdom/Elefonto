import assert from "node:assert/strict";
import { test } from "node:test";
import {
  circleIsGone,
  dropHosting,
  familyLink,
  type Hosting,
  hosting,
  hostOf,
  keepHosting,
  keepSeat,
  keptSeat,
  type Seat,
} from "./kept.ts";

function store() {
  const all = new Map<string, string>();
  return () => ({
    getItem: (key: string) => all.get(key) ?? null,
    setItem: (key: string, value: string) => void all.set(key, value),
    removeItem: (key: string) => void all.delete(key),
  });
}

const HOST: Hosting = { id: "1", code: "abc", host_key: "key", ends_at: "2026-12-29T10:00:00Z", language: "ta" };
const SEAT: Seat = { code: "abc", seat: "seat", name: "Amma", language: "ta" };

test("whoever made the link finds it again until the day is over", () => {
  const own = store();
  keepHosting(HOST, own);
  assert.deepEqual(hosting(new Date("2026-12-29T09:59:00Z"), own), HOST);
  assert.equal(hosting(new Date("2026-12-29T10:00:00Z"), own), null);
  assert.equal(hosting(new Date("2026-12-28T10:00:00Z"), own), null); // and it isn't kept any longer
});

test("the calls of circles and the one without a circle don't push each other out", () => {
  const own = store();
  const now = new Date("2026-12-29T09:00:00Z");
  const nani: Hosting = { ...HOST, id: "2", code: "nani", circle_id: 7 };
  const team: Hosting = { ...HOST, id: "3", code: "team", circle_id: 8, ends_at: "2026-12-29T11:00:00Z" };
  for (const one of [HOST, nani, team]) keepHosting(one, own);
  assert.deepEqual(hosting(now, own), HOST); // what "Your family call is open" speaks of
  for (const one of [HOST, nani, team]) assert.deepEqual(hostOf(one.code, now, own), one);
  assert.equal(hostOf("another", now, own), null);
  assert.deepEqual(hostOf("", now, own), team); // an alert opens the page without a code

  keepHosting({ ...nani, code: "changed" }, own); // after someone was taken out
  assert.equal(hostOf("nani", now, own), null);
  assert.equal(hostOf("changed", now, own)?.circle_id, 7);
  dropHosting("2", own);
  assert.equal(hostOf("changed", now, own), null);
  assert.deepEqual(hostOf("team", now, own), team);
  assert.deepEqual(hosting(now, own), HOST);
  assert.equal(hostOf("team", new Date("2026-12-29T11:00:00Z"), own), null);
  dropHosting("1", own);
  assert.equal(hosting(now, own), null);
});

test("the call of a deleted circle can still be ended from this browser", () => {
  const own = store();
  const now = new Date("2026-12-29T09:00:00Z");
  keepHosting({ ...HOST, circle_id: 7 }, own);
  circleIsGone(8, now, own);
  assert.equal(hosting(now, own), null);
  circleIsGone(7, now, own);
  assert.deepEqual(hosting(now, own), HOST);
});

test("a call found again on another device says nothing about what its host speaks", () => {
  const own = store();
  const { language, ...found } = HOST;
  keepHosting({ ...found, circle_id: 7 }, own);
  assert.equal(hostOf("abc", new Date("2026-12-29T09:00:00Z"), own)?.language, undefined);
  assert.ok(language);
});

test("a seat belongs to one link only", () => {
  const own = store();
  keepSeat(SEAT, own);
  assert.deepEqual(keptSeat("abc", own), SEAT);
  assert.equal(keptSeat("another", own), null);
  keepSeat(null, own);
  assert.equal(keptSeat("abc", own), null);
});

test("a browser that keeps nothing, or something odd, is no reason to fail", () => {
  const refuses = () => {
    throw new Error("SecurityError");
  };
  keepHosting(HOST, refuses);
  assert.equal(hosting(new Date(), refuses), null);
  for (const odd of ["{", "null", "3", "[]", '{"code":"abc","seat":"s","name":"A","language":"xx"}']) {
    const own = store();
    own().setItem("family-seat", odd);
    own().setItem("family-host", odd);
    own().setItem("family-host-circles", odd);
    assert.equal(hostOf("abc", new Date(), own), null);
    assert.equal(keptSeat("abc", own), null);
    assert.equal(hosting(new Date(), own), null);
  }
});

test("the code of a link never reaches a server", () => {
  const link = new URL(familyLink("abc", "https://example.test/people/family"));
  assert.equal(link.pathname + link.search, "/family");
  assert.equal(link.hash, "#abc");
});
