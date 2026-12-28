"use client";

import { useEffect, useState } from "react";
import type { Language } from "@/lib/languages";
import { familyWords, loadFamilyWords } from "@/lib/family/words";

/**
 * The words in a language, and which one they really are in: the one before stays until they are
 * here, and English if they never come. Null at first, so that nobody sees another language flash by.
 */
export function useFamilyWords(language: Language | null) {
  const [shown, setShown] = useState<Language | null>(null);
  useEffect(() => {
    if (!language) return;
    let active = true;
    loadFamilyWords(language).then(
      () => active && setShown(language),
      () => active && setShown((before) => before ?? "en"),
    );
    return () => {
      active = false;
    };
  }, [language]);
  const words = shown && familyWords(shown);
  return words ? { words, shown } : null;
}
