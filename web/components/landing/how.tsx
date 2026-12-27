"use client";

import { useState } from "react";
import { loadWords } from "@/lib/words";
import { ALL_LANGUAGES, htmlLang, type Language, LANGUAGES } from "@/lib/languages";
import { chip } from "@/lib/ui";
import { remember, useChosenLanguage } from "../screens";
import { Translated } from "./translated";
import { TryACall } from "./try-a-call";

/**
 * How it works, in a language to pick and in English. It is the same choice as "Language of the app"
 * higher up, so the app opens in it too. With English, the other one is Hindi. For someone who has a
 * space already (`inside`) it changes only the examples: their language is in Settings.
 */
export function HowItWorks({ inside }: { inside?: boolean }) {
  const remembered = useChosenLanguage();
  const [picked, setPicked] = useState<Language | null>(null);
  const chosen = (inside && picked) || remembered;
  const theirs = chosen === "en" ? "hi" : chosen;

  function choose(language: Language) {
    if (inside) return setPicked(language);
    remember(language);
    loadWords(language).catch(() => {}); // ahead of "Try it", which fetches them itself if this fails
  }

  return (
    <section className="mx-auto w-full max-w-7xl px-3 pt-16 md:px-10 md:pt-24">
      <div className="px-3 text-center">
        <h2 className="text-4xl leading-tight font-semibold tracking-tight md:text-6xl">How it works</h2>
        <fieldset className="mt-3">
          <legend className="mx-auto text-xl text-muted">In your language, and in English</legend>
          <div className="mx-auto mt-6 flex max-w-4xl flex-wrap justify-center gap-2 md:gap-3">
            {ALL_LANGUAGES.map((language) => (
              <label key={language} className={`${chip} flex min-h-12 items-center px-4 md:px-5`}>
                <input
                  type="radio"
                  name="example-language"
                  value={language}
                  checked={language === chosen}
                  onChange={() => choose(language)}
                  className="absolute inset-0 cursor-pointer opacity-0"
                />
                <span lang={htmlLang(language)}>{LANGUAGES[language].own}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-4 md:mt-12 md:gap-6 lg:grid-cols-[repeat(2,minmax(0,1fr))]">
        <TryACall key={theirs} theirs={theirs} />
        <Translated key={`${theirs} translated`} theirs={theirs} />
      </div>
    </section>
  );
}
