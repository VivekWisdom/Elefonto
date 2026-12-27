"use client";

import { useEffect, useState } from "react";
import { htmlLang, isLanguage, type Language, LANGUAGES } from "@/lib/languages";
import { fromBrowser, SETTLE_MS, SUGGEST, WAIT_MS } from "@/lib/offer";
import { en } from "@/lib/words/en";
import { hasChosen, remember, useHasChosen } from "../screens";
import { switchTo } from "./in-language";
import { Languages } from "./languages";
import { isFinished, loadPageWords, pageWordsIn } from "./page-words";

/** The language to offer, if there is one that the page is finished in. */
async function find(signal: AbortSignal): Promise<Language | undefined> {
  let language = fromBrowser(navigator.languages);
  if (!language) {
    const answer = await fetch(SUGGEST, { signal });
    const code = answer.status === 200 ? await answer.text() : "";
    if (isLanguage(code)) language = code;
  }
  if (!language || language === "en" || !isFinished(language)) return;
  await loadPageWords(language);
  return language;
}

const button =
  "flex min-h-12 items-center justify-center gap-1.5 rounded-full px-4 text-lg font-semibold focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground";

function ignore(event: Event) {
  event.preventDefault();
  event.stopPropagation();
}

/**
 * Asks someone new, once, whether they'd like the page in the language that probably suits them. It
 * never changes the page by itself. It comes only while the page is untouched at its top: whoever
 * is already reading has the button above it.
 */
export function Offer() {
  const [offered, setOffered] = useState<Language | null>(null);
  const chosen = useHasChosen(); // here, or in the menu above
  const words = !chosen && offered && pageWordsIn(offered)?.offer;

  useEffect(() => {
    if (hasChosen() || window.scrollY > 0) return;
    const wait = new AbortController();
    const { signal } = wait;
    const stop = () => wait.abort();
    const late = setTimeout(stop, WAIT_MS);
    for (const touch of ["pointerdown", "scroll"]) {
      window.addEventListener(touch, stop, { passive: true, signal });
    }
    find(signal)
      .then((language) => {
        if (!language || signal.aborted || hasChosen()) return;
        setOffered(language);
        // A finger may be on its way to what has just moved down, so its press must do nothing.
        const press = { capture: true, signal: AbortSignal.timeout(SETTLE_MS) };
        window.addEventListener("click", ignore, press);
      })
      .catch(() => {}) // no answer, no offer
      .finally(() => {
        clearTimeout(late);
        stop();
      });
    return stop;
  }, []);

  function choose(language: Language) {
    // The buttons go, so whoever uses a keyboard goes on from the title.
    const next = () => document.querySelector<HTMLElement>("h1")?.focus({ preventScroll: true });
    if (language !== "en") return void switchTo(language).then(next);
    remember("en");
    next();
  }

  return (
    <div aria-live="polite">
      {offered && words && (
        <section
          lang={htmlLang(offered)}
          aria-label={words.question}
          onKeyDown={(event) => event.key === "Escape" && choose("en")}
          className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 pb-4 md:px-10"
        >
          <p className="leading-snug">
            <span className="block text-xl font-semibold">{words.question}</span>
            <span lang="en" className="block text-lg text-muted">
              See this page in {en.callLanguages[offered]}?
            </span>
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => choose(offered)} className={`${button} bg-accent text-white`}>
              {LANGUAGES[offered].own}
            </button>
            <button
              type="button"
              lang="en"
              onClick={() => choose("en")}
              className={`${button} border-2 border-foreground/20`}
            >
              Stay in English
            </button>
            <Languages
              label={`${words.others}, Other languages`}
              value=""
              onChoose={choose}
              className={`${button} border-2 border-foreground/20 max-md:px-3`}
            >
              <span aria-hidden className="max-md:sr-only">
                {words.others}
              </span>
            </Languages>
          </div>
        </section>
      )}
    </div>
  );
}
