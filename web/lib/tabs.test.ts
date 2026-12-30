import assert from "node:assert/strict";
import { test } from "node:test";
import { tabOf } from "./tabs.ts";

test("every page shows the tab it is in", () => {
  const pages = {
    "/": "/",
    "/calendar": "/calendar",
    "/calendar/week": "/people",
    "/people": "/people",
    "/people/12": "/people",
    "/people/new": "/people",
    "/settings": "/settings",
    "/voice": "/settings",
    "/long-calls": "/settings",
    "/long-call": null,
    "/admin": "/settings",
    "/numbers": "/settings",
    "/live": null,
    "/join": null,
  };
  for (const [path, tab] of Object.entries(pages)) assert.equal(tabOf(path), tab, path);
});
