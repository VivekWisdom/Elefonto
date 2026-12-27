"use client";

import { useRef, useState } from "react";
import { ALL_LANGUAGES, htmlLang, type Language, LANGUAGES, nameInList } from "@/lib/languages";

const AT_ONCE_MS = 100;

/**
 * A button with a globe that opens the list of all languages, each in its own letters. On some
 * computers an arrow key changes a closed list at once. A `careful` one, which has no language yet,
 * then only shows what it is on, and decides with Enter or when the list is left.
 */
export function Languages({
  label,
  value,
  careful,
  onChoose,
  className,
  children,
}: {
  label: string;
  value?: Language;
  careful?: boolean;
  onChoose: (language: Language) => void;
  className: string;
  children: React.ReactNode;
}) {
  const [on, setOn] = useState<Language | null>(null);
  const key = useRef(-Infinity); // when one was last pressed. An opened list takes longer to answer.

  function decide() {
    setOn(null);
    if (on) onChoose(on);
  }

  return (
    <label className={`${className} relative has-[:focus-visible]:outline-4 has-[:focus-visible]:outline-foreground`}>
      <svg viewBox="0 0 24 24" aria-hidden className="size-6 shrink-0 fill-none stroke-current stroke-2">
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c3 3 3.5 6 3.5 9s-.5 6-3.5 9c-3-3-3.5-6-3.5-9S9 6 12 3Z" />
      </svg>
      {on ? (
        <span aria-hidden lang={htmlLang(on)}>
          {LANGUAGES[on].own}
        </span>
      ) : (
        children
      )}
      {/* The browser's own list, over the whole button. */}
      <select
        aria-label={label}
        value={on ?? value ?? ""}
        onKeyDown={(event) => {
          key.current = event.key === "Enter" ? -Infinity : event.timeStamp;
          if (event.key === "Enter") decide();
          if (event.key === "Escape") setOn(null);
        }}
        onChange={(event) => {
          const language = event.target.value as Language;
          if (careful && event.timeStamp - key.current < AT_ONCE_MS) setOn(language);
          else onChoose(language);
        }}
        onBlur={(event) => {
          if (document.activeElement !== event.target) decide(); // not when only the window is left
        }}
        className="absolute inset-0 size-full cursor-pointer opacity-0"
      >
        {!value && <option value="" disabled hidden />}
        {ALL_LANGUAGES.map((language) => (
          <option key={language} value={language} lang={htmlLang(language)}>
            {nameInList(language)}
          </option>
        ))}
      </select>
    </label>
  );
}
