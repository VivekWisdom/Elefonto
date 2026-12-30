import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";
import { pathToFileURL } from "node:url";
import { madeUpMe } from "./made-up-people.ts";
import { replace } from "./testing/screen.ts";
import { en } from "./words/en.ts";

// The real React here: what it draws on the server is what it expects when a page starts in the browser.
// Asked for as `next` does, because our own files get the one of `screen.ts`.
const ofNext = createRequire(new URL("../node_modules/next/package.json", import.meta.url));
const react = ofNext("react");
const file = JSON.stringify(pathToFileURL(ofNext.resolve("react")));
replace("react", `import react from ${file}; export const { ${Object.keys(react)} } = react;`);

test("a part of the page that starts late begins as the server drew it", async () => {
  const { createElement } = react;
  const { renderToString } = await import("react-dom/server");
  const { BelongsTo, useAsked, useMe } = await import("../components/screens.tsx");
  // By then the page around it already knows whose space it is. The menu drew the elephant's button at
  // once, and React threw all of the menu away, because the server had drawn none.
  const Menu = () => `${useMe()?.name ?? "nobody yet"}, ${useAsked()}`;
  const around = createElement(BelongsTo, { me: madeUpMe(en) }, createElement(Menu));
  assert.equal(renderToString(around), "nobody yet, false");
});
