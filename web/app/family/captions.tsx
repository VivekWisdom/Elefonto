"use client";

import { useEffect, useRef, useState } from "react";
import type { Line } from "@/lib/family/room";
import type { FamilyWords } from "@/lib/family/words";
import { htmlLang, type Language } from "@/lib/languages";

export const SIZES = ["normal", "large", "largest"] as const;
export type Size = (typeof SIZES)[number];

/** The newest line, and the ones before it. */
const LETTERS: Record<Size, [string, string]> = {
  normal: ["text-2xl", "text-lg"],
  large: ["text-4xl", "text-2xl"],
  largest: ["text-5xl", "text-4xl"],
};
/** This near to the end they are reading along, so the newest line is brought into view. */
const NEAR = 80;
const SPACE = 6; // above a line that is longer than the box

type Props = {
  words: FamilyWords;
  me: string;
  language: Language;
  lines: Line[];
  /** The one the AI says aloud right now. */
  aloud: string | null;
  size: Size;
  /** What stands here while nobody has said anything. */
  children: React.ReactNode;
};

/**
 * What everyone says, in the reader's language. It moves by itself only for someone who reads along,
 * never while they look something up. Whoever listens hears the same words, so a screen reader can
 * read them here but doesn't call them out over the voices.
 */
export function Captions({ words: t, me, language, lines, aloud, size, children }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const along = useRef(true);
  const [behind, setBehind] = useState(false);
  const [shown, setShown] = useState<string | null>(null);

  /** To its first word, if it is longer than the box. */
  function toNewest() {
    along.current = true;
    setBehind(false);
    const own = box.current;
    const newest = own?.querySelector("ol > li:last-child");
    if (!own) return;
    const top = newest ? newest.getBoundingClientRect().top - own.getBoundingClientRect().top - SPACE : 0;
    own.scrollTo({ top: newest ? Math.min(own.scrollTop + top, own.scrollHeight - own.clientHeight) : 0 });
  }

  useEffect(() => {
    if (along.current) toNewest();
    else setBehind(true);
  }, [lines, size]);

  // The box gets smaller when a notice comes above it, and must not hide the newest line then.
  useEffect(() => {
    const own = box.current;
    if (!own) return;
    const watch = new ResizeObserver(() => along.current && toNewest());
    watch.observe(own);
    return () => watch.disconnect();
  }, []);

  const last = lines.at(-1)?.id;
  const [newest, before] = LETTERS[size];
  return (
    <div className="relative flex min-h-48 flex-1 basis-0 flex-col tight:min-h-[70dvh]">
      <div
        ref={box}
        role="log"
        aria-live="off"
        aria-label={t.said}
        tabIndex={0}
        onScroll={({ currentTarget: at }) => {
          const newest = at.querySelector("ol > li:last-child")?.getBoundingClientRect();
          const end = at.getBoundingClientRect().bottom;
          // Near the end, or at the beginning of a newest line that is longer than the box.
          along.current =
            at.scrollHeight - at.scrollTop - at.clientHeight < NEAR || Boolean(newest && newest.top < end - NEAR);
          if (along.current) setBehind(false);
        }}
        className="absolute inset-0 overflow-y-auto overscroll-contain rounded-3xl bg-white p-3 focus-visible:outline-4 focus-visible:outline-foreground"
      >
        {lines.length === 0 ? (
          <div className="flex min-h-full flex-col justify-center gap-2 text-center text-xl text-muted">{children}</div>
        ) : (
          <ol className="flex min-h-full flex-col justify-end gap-3">
            {lines.map((line) => {
              const letters = line.id === last ? `${newest} font-semibold` : `${before} text-foreground/75`;
              const own = line.from === me;
              const theirs = line.originalLanguage ? htmlLang(line.originalLanguage) : undefined;
              return (
                <li
                  key={line.id}
                  className={`max-w-[94%] rounded-2xl px-3 py-2 ${own ? "self-end bg-foreground/5" : "self-start bg-[#dbe8df]"} ${line.id === aloud ? "ring-3 ring-accent" : ""}`}
                >
                  <span className="block truncate text-lg leading-snug font-semibold text-accent">{own ? t.you : line.name}</span>
                  {line.text === null ? (
                    <>
                      <span className="block text-lg text-muted">{t.notTranslated}</span>
                      <span lang={theirs} className={`block leading-snug ${letters}`}>
                        {line.original}
                      </span>
                    </>
                  ) : line.original ? (
                    <button
                      type="button"
                      aria-expanded={shown === line.id}
                      onClick={() => setShown(shown === line.id ? null : line.id)}
                      className="block min-h-12 w-full rounded-lg text-left"
                    >
                      <span lang={htmlLang(language)} className={`block leading-snug ${letters}`}>
                        {line.text}
                      </span>
                      {shown === line.id ? (
                        <span className="mt-1 block border-t border-foreground/15 pt-1 text-lg leading-snug font-normal">
                          <span className="block text-base text-muted">{t.inTheirWords}</span>
                          <span lang={theirs}>{line.original}</span>
                        </span>
                      ) : (
                        <span className="mt-0.5 flex min-h-5 items-center gap-1 text-base font-normal text-muted">
                          <svg viewBox="0 0 24 24" aria-hidden className="size-4 fill-none stroke-current stroke-3" strokeLinecap="round" strokeLinejoin="round">
                            <path d="m6 9 6 6 6-6" />
                          </svg>
                          <span className={line.id === last ? "" : "sr-only"}>{t.inTheirWords}</span>
                        </span>
                      )}
                    </button>
                  ) : (
                    <span className={`block leading-snug ${letters}`}>{line.text}</span>
                  )}
                </li>
              );
            })}
          </ol>
        )}
      </div>
      {behind && (
        <button
          type="button"
          onClick={toNewest}
          className="absolute bottom-3 left-1/2 min-h-12 max-w-[90%] -translate-x-1/2 rounded-full bg-accent px-5 text-lg font-semibold text-white shadow-lg"
        >
          {t.newest}
        </button>
      )}
    </div>
  );
}
