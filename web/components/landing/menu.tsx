"use client";

import { ALL_LANGUAGES, htmlLang, type Language, LANGUAGES } from "@/lib/languages";
import { loadWords } from "@/lib/words";
import { remember, useChosenLanguage } from "../screens";

const item =
  "flex min-h-12 items-center gap-1.5 rounded-full border-2 border-foreground/20 px-2 text-base font-semibold md:px-4 md:text-xl";

/**
 * The right side of the top of the page. The language chosen here is the one the app opens in, and
 * the one "How it works" is shown in. Someone who has a space (`inside`) has theirs in Settings.
 */
export function Menu({ inside }: { inside?: boolean }) {
  const chosen = useChosenLanguage();

  function choose(language: Language) {
    remember(language);
    loadWords(language).catch(() => {}); // ahead of "Try it", which fetches them itself if this fails
  }

  return (
    <nav aria-label="Menu" className="flex shrink-0 items-center gap-1.5 md:gap-3">
      <a
        href="#how-it-works"
        className={`${item} justify-center max-md:min-w-12 focus-visible:outline-4 focus-visible:outline-foreground`}
      >
        <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current stroke-2 md:hidden">
          <path strokeLinejoin="round" d="M12 6c-2-1.6-5-2-9-2v14c4 0 7 .4 9 2 2-1.6 5-2 9-2V4c-4 0-7 .4-9 2Zm0 0v14" />
        </svg>
        <span className="max-md:sr-only">Guide</span>
      </a>
      {!inside && (
        <label
          className={`${item} relative has-[:focus-visible]:outline-4 has-[:focus-visible]:outline-foreground`}
        >
          <svg viewBox="0 0 24 24" aria-hidden className="size-6 shrink-0 fill-none stroke-current stroke-2">
            <circle cx="12" cy="12" r="9" />
            <path d="M3 12h18M12 3c3 3 3.5 6 3.5 9s-.5 6-3.5 9c-3-3-3.5-6-3.5-9S9 6 12 3Z" />
          </svg>
          <span aria-hidden lang={htmlLang(chosen)}>
            {LANGUAGES[chosen].own}
          </span>
          {/* The browser's own list, over the whole button. */}
          <select
            aria-label="Language"
            value={chosen}
            onChange={(event) => choose(event.target.value as Language)}
            className="absolute inset-0 size-full cursor-pointer opacity-0"
          >
            {ALL_LANGUAGES.map((language) => (
              <option key={language} value={language} lang={htmlLang(language)}>
                {LANGUAGES[language].own}
              </option>
            ))}
          </select>
        </label>
      )}
    </nav>
  );
}
