"use client";

import { useEffect } from "react";
import { htmlLang, type Language } from "@/lib/languages";
import { loadWords } from "@/lib/words";
import { type MoreWords, remember, Screens, useShownLanguage } from "../screens";
import { loadPageWords, pageWordsIn } from "./page-words";
import { en } from "./page-words/en";

const PAGE: MoreWords = { here: (language) => pageWordsIn(language) !== undefined, load: loadPageWords };

/** The language the landing page is shown in, and its words. */
export function usePage() {
  const language = useShownLanguage(PAGE);
  return { language, t: pageWordsIn(language) ?? en };
}

/**
 * The choice counts at once, for the main button too, and the newest one wins. `Screens` changes the page
 * when all its words are here, so that it never shows half of each. Done when they are.
 */
export async function switchTo(language: Language) {
  remember(language);
  await Promise.all([loadPageWords(language), loadWords(language)]).catch(() => {});
}

function Head({ inside }: { inside?: boolean }) {
  const { language, t } = usePage();
  const title = inside ? t.how.title : t.title;
  useEffect(() => {
    document.title = title;
  }, [title]);
  useEffect(() => {
    document.documentElement.lang = htmlLang(language);
    return () => {
      document.documentElement.lang = "en"; // the other pages say theirs further in
    };
  }, [language]);
  return null;
}

/** The landing page in the language of its reader: from this browser, or `inside` from their space. */
export function InLanguage({ inside, children }: { inside?: boolean; children: React.ReactNode }) {
  return (
    <Screens space={inside === true} more={PAGE}>
      <Head inside={inside} />
      {children}
    </Screens>
  );
}
