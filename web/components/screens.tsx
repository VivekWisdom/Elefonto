"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { apiHere, ownApi } from "@/lib/api";
import { field, label } from "@/lib/ui";
import { ALL_LANGUAGES, htmlLang, isLanguage, type Language, nameInList } from "@/lib/languages";
import type { Me } from "@/lib/people";
import { loadWords, type Words, wordsIn } from "@/lib/words";
import { en } from "@/lib/words/en";
import { SMALL } from "@/lib/words/small";
import { UnlessDeactivated } from "./deactivated";

/** The setting is kept with the user. This copy lets the next visit start in it at once. */
const KEY = "language";
/** That a language was chosen here at all, English too. Then the landing page offers none. */
const CHOSEN = "language-chosen";
const watching = new Set<() => void>();

/** The language this browser last showed the screens in, even where the page itself is English. */
export function remembered(): Language {
  try {
    const kept = localStorage.getItem(KEY);
    return isLanguage(kept) ? kept : "en";
  } catch {
    return "en";
  }
}

export function hasChosen() {
  try {
    return localStorage.getItem(CHOSEN) !== null || localStorage.getItem(KEY) !== null;
  } catch {
    return true; // it could never be remembered, so it would be asked at every visit
  }
}

export function remember(language: Language) {
  try {
    localStorage.setItem(CHOSEN, "1");
    if (language === "en") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, language);
  } catch {
    // The browser keeps nothing for this site, so the screens stay in English.
  }
  tell();
}

function tell() {
  watching.forEach((changed) => changed());
}

/** Words that a page needs besides the app's own, as the landing page does. */
export type MoreWords = { here: (language: Language) => boolean; load: (language: Language) => Promise<void> };
const NO_MORE: MoreWords = { here: () => true, load: async () => {} };

/** What the screens were last in. They stay in it while the words for another are fetched. */
let last: Language = "en";

/** The same, but the one before, or English, until the words for it are here. */
function shown(more = NO_MORE): Language {
  const here = (language: Language) => wordsIn(language) && more.here(language);
  return [remembered(), last].find(here) ?? "en";
}

function watch(changed: () => void) {
  watching.add(changed);
  window.addEventListener("storage", changed); // changed in another tab
  return () => {
    watching.delete(changed);
    window.removeEventListener("storage", changed);
  };
}

// Pages are made beforehand in English. Hides that until React has put the other language in.
// Not for longer than `SLOW_MS`, or a file that never comes would leave the page empty.
const SLOW_MS = 3000;
const HIDE_ENGLISH = `try{if(localStorage.getItem("${KEY}")){const s=document.currentScript.parentElement;s.style.visibility="hidden";setTimeout(()=>{s.dataset.late="1";s.style.visibility=""},${SLOW_MS})}}catch{}`;

// So that an answer from before a choice was saved can't undo that choice.
let saving = 0;
let saves = 0;

async function save(language: Language, send: ReturnType<typeof apiHere>) {
  saving += 1;
  try {
    await send("/api/me", { method: "PATCH", json: { language } });
  } finally {
    saving -= 1;
    saves += 1;
  }
}

/** Whether we are inside `Screens`, and whether this browser has a space to save a choice in. */
const Inside = createContext<{
  screens: boolean;
  me: Me | null;
  asked: boolean;
  askAgain: () => void;
  more: MoreWords;
}>({
  screens: false,
  me: null,
  asked: false,
  askAgain: () => {},
  more: NO_MORE,
});

const never = () => () => {};

/**
 * False while the browser takes over a part that the server drew. The menu is taken over late, when we
 * may know already whose space it is. The server never does, and React throws away what looks different.
 */
function useTakenOver() {
  return useSyncExternalStore(never, () => true, () => false);
}

/** Whose space it is. Null until we know, and without a space. */
export function useMe() {
  const { me } = useContext(Inside);
  return useTakenOver() ? me : null;
}

/** Whether the server has said, or failed to say, whose space it is. Until then `useMe` means nothing. */
export function useAsked() {
  const { asked } = useContext(Inside);
  return useTakenOver() && asked;
}

/** Asks the server again whose space it is. What we know stays until it answers. */
export const useAskAgain = () => useContext(Inside).askAgain;

/** On the tour: the screens inside belong to someone made up, or to nobody. */
export function BelongsTo({ me, children }: { me: Me | null; children: React.ReactNode }) {
  return <Inside value={{ ...useContext(Inside), me }}>{children}</Inside>;
}

/** Reads the browser itself, so that parts of a page React wakes later still start in English. */
function useLanguage(which: () => Language) {
  return useSyncExternalStore<Language>(watch, which, () => "en");
}

/** Whether a language was ever chosen in this browser. */
export function useHasChosen() {
  return useSyncExternalStore(watch, hasChosen, () => true);
}

/** The language chosen in this browser, also outside `Screens`. */
export function useChosenLanguage() {
  return useLanguage(remembered);
}

/** The language a page with words of its own is shown in. */
export function useShownLanguage(more: MoreWords) {
  return useLanguage(() => shown(more));
}

/** The words for the user's language. Always English outside `Screens`. */
export function useWords(): Words {
  const { screens, more } = useContext(Inside);
  const language = useShownLanguage(more); // the same as the page around it
  return (screens && wordsIn(language)) || en;
}

/** The language of `useWords`. */
export function useScreenLanguage(): Language {
  const { screens, more } = useContext(Inside);
  const language = useShownLanguage(more);
  return screens && wordsIn(language) ? language : "en";
}

/**
 * A word in every language at once, with CSS showing the one that `Screens` is in. For the few
 * behind their own Suspense, such as the tabs, which would otherwise show in English for a moment.
 */
export function Small({ word }: { word: keyof (typeof SMALL)["en"] }) {
  return ALL_LANGUAGES.map((language) => (
    <span key={language} data-only={htmlLang(language)}>
      {SMALL[language][word]}
    </span>
  ));
}

/**
 * Shows everything inside it in the user's language. Without a `space` nobody is asked whose it is,
 * and what this browser remembers counts.
 */
export function Screens({
  children,
  space = true,
  more = NO_MORE,
}: {
  children: React.ReactNode;
  space?: boolean;
  more?: MoreWords;
}) {
  const language = useShownLanguage(more);
  const wanted = useLanguage(remembered);
  const [me, setMe] = useState<Me | null>(null);
  const [asked, setAsked] = useState(false);
  const turn = useRef(0); // only the newest answer counts, and none once the page is gone
  const root = useRef<HTMLDivElement>(null);
  const seen = useRef(false); // once it shows, it is never hidden again

  function show() {
    seen.current = true;
    root.current?.style.removeProperty("visibility");
  }

  const askAgain = useCallback(() => {
    const before = saves;
    const mine = (turn.current += 1);
    ownApi<Me>("/api/me").then(
      (found) => {
        if (turn.current !== mine) return;
        if (!saving && saves === before) remember(found.language);
        setMe(found);
        setAsked(true);
      },
      () => turn.current === mine && setAsked(true), // nobody's space yet, or offline: the page itself says so
    );
  }, []);

  useEffect(() => {
    if (!space) return;
    askAgain();
    return () => {
      turn.current += 1;
      setAsked(false);
      setMe(null); // coming back asks again, so an old answer can't undo a new choice
    };
  }, [space, askAgain]);

  useEffect(() => {
    // Without them the page stays as it is, which is better than nothing.
    Promise.all([more.load(wanted), loadWords(wanted)]).then(tell, show);
  }, [wanted, more]);

  useLayoutEffect(() => {
    // Also when only the wanted one changes: this browser remembered Hindi, the account says English.
    if (language === remembered()) {
      last = language;
      show();
    }
    if (seen.current || !root.current || root.current.dataset.late) return;
    // Also for someone who comes here by a link in the app, where the script below doesn't run.
    root.current.style.visibility = "hidden";
    const late = setTimeout(show, SLOW_MS);
    return () => clearTimeout(late);
  }, [language, wanted]);

  return (
    <div ref={root} lang={htmlLang(language)} data-screens={htmlLang(language)} className="contents" suppressHydrationWarning>
      <script
        type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
        suppressHydrationWarning
        dangerouslySetInnerHTML={{ __html: HIDE_ENGLISH }}
      />
      <Inside value={{ screens: true, me, more, asked, askAgain }}>
        <UnlessDeactivated>{children}</UnlessDeactivated>
      </Inside>
    </div>
  );
}

/**
 * Changes the language of the screens. Calls have their own, on each person. Without a space the
 * choice stays in this browser, and `TryIt` saves it with the space it opens.
 */
export function LanguageChoice({ withoutSpace = false }: { withoutSpace?: boolean }) {
  const t = useWords();
  const chosen = useLanguage(remembered);
  const hasSpace = useMe() !== null;
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!hasSpace && !withoutSpace) return null;

  async function choose(language: Language) {
    const before = remembered();
    const send = apiHere(); // now: they may go on to the tour while the words load
    setFailed(false);
    setBusy(true);
    try {
      await loadWords(language);
      remember(language);
      if (!withoutSpace) await save(language, send);
    } catch {
      remember(before);
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <label className="flex flex-col gap-2">
        {/* Someone who can't read the words here can still find the list. */}
        <span className={`${label} flex items-center gap-2`}>
          <Globe />
          {t.choice.label}
        </span>
        <select
          value={chosen}
          disabled={busy}
          onChange={(event) => void choose(event.target.value as Language)}
          className={field}
        >
          {ALL_LANGUAGES.map((language) => (
            <option key={language} value={language} lang={htmlLang(language)}>
              {nameInList(language)}
            </option>
          ))}
        </select>
      </label>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {t.didntSave}
        </p>
      )}
    </div>
  );
}

function Globe() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current stroke-2">
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3c3 3 3.5 6 3.5 9s-.5 6-3.5 9c-3-3-3.5-6-3.5-9S9 6 12 3Z" />
    </svg>
  );
}
