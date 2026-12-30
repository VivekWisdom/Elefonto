"use client";

import { useState } from "react";
import { alone, Named } from "@/components/alone";
import { Chevron } from "@/components/chevron";
import { LogoMark } from "@/components/logo/logo-mark";
import { asName } from "@/lib/family/room";
import type { FamilyWords } from "@/lib/family/words";
import type { Language } from "@/lib/languages";
import { card, field, hint, label, primary, title } from "@/lib/ui";
import { LanguageField } from "./language-field";

/** What the API says about a call before anyone comes in. */
export type Look = {
  /** Their first name. Null when the call is over. */
  host: string | null;
  people: number;
  room_for: number;
  languages: Language[];
  state: "open" | "full" | "over";
  /** Whether an AI may translate this call. */
  ai: boolean;
};

type Props = {
  words: FamilyWords;
  look: Look;
  busy: boolean;
  /** They made the link themselves. */
  host: boolean;
  language: Language | null;
  onLanguage: (language: Language) => void;
  name: string;
  onName: (name: string) => void;
  onCome: () => void;
};

/** Read before anyone comes in: who invites, what happens, and their own yes. */
export function AtTheDoor({ words: t, look, busy, host, language, onLanguage, name, onName, onCome }: Props) {
  const [agreed, setAgreed] = useState(false);

  return (
    <main className={`${alone} gap-6 px-5 py-6 lg:max-w-5xl lg:gap-10`}>
      <Named mark />
      <header className="flex items-center gap-4">
        <LogoMark state="ringing" className="size-20" />
        <h1 className={`${title} min-w-0 text-3xl`}>{host ? t.yours : t.invites(look.host ?? "?")}</h1>
      </header>
      <form
        // On a computer: what happens at the left, and what they fill in beside it.
        className="flex flex-1 flex-col gap-6 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-16 lg:*:col-start-2"
        onSubmit={(event) => {
          event.preventDefault();
          onCome(); // still in the press, which lets the page play sound
        }}
      >
        <LanguageField words={t} value={language} onChange={onLanguage} disabled={busy} />
        <section className={`${card} flex flex-col gap-3 text-xl leading-snug lg:col-start-1! lg:row-span-4 lg:row-start-1 lg:bg-background lg:shadow-none`}>
          <p>{t.everyoneOwn}</p>
          <p className="font-semibold">{look.ai ? t.aiHears : t.aiFull}</p>
          {look.ai && <p>{t.youRead}</p>}
          <p>{t.notKept}</p>
          <details>
            <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 text-lg font-semibold [&::-webkit-details-marker]:hidden">
              <span className="text-muted [[open]>summary>&]:rotate-90">
                <Chevron />
              </span>
              {t.goodToKnow}
            </summary>
            <ul className="flex list-disc flex-col gap-2 pb-2 pl-6 text-lg">
              <li>{t.headphones}</li>
              <li>{t.mistakes}</li>
              <li>{t.mayStop}</li>
              <li>{t.halfHour}</li>
              <li>{t.safety}</li>
              <li>
                <a href="/privacy" target="_blank" rel="noreferrer" className="underline underline-offset-4">
                  {t.privacy}
                </a>
              </li>
            </ul>
          </details>
        </section>
        <label className="flex flex-col gap-2">
          <span className={label}>{t.name}</span>
          <input
            required
            value={name}
            disabled={busy}
            autoComplete="given-name"
            enterKeyHint="done"
            onChange={(event) => onName(asName(event.target.value))}
            className={field}
          />
          <span className={hint}>{t.nameAbout}</span>
        </label>
        <label className="flex min-h-12 cursor-pointer items-start gap-4 text-xl leading-snug">
          <input
            type="checkbox"
            required
            checked={agreed}
            disabled={busy}
            onChange={(event) => setAgreed(event.target.checked)}
            className="mt-0.5 size-8 shrink-0 accent-accent"
          />
          <span className="min-w-0">
            {t.adult} {t.agree}
          </span>
        </label>
        <div className="flex flex-col gap-3">
          <button
            type="submit"
            disabled={busy || !agreed || !language || !name.trim()}
            className={primary}
          >
            {busy ? t.opening : t.join}
          </button>
          <p className={`${hint} text-center`}>{t.micNext}</p>
          {look.people > 0 && <p className={`${hint} text-center`}>{t.hereNow(look.people)}</p>}
        </div>
      </form>
    </main>
  );
}
