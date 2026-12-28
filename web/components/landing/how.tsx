"use client";

import { TryLink } from "@/components/try-link";
import { secondary } from "@/lib/ui";
import { usePage } from "./in-language";
import { Translated } from "./translated";
import { TryACall } from "./try-a-call";

/**
 * How it works, in the language of the page: all in English, or in the chosen one with the English
 * below what is said. A translated call needs two languages, so with English the other one there is
 * Hindi.
 */
export function HowItWorks() {
  const { language, t } = usePage();
  const other = language === "en" ? "hi" : language;

  return (
    <section id="how-it-works" className="mx-auto w-full max-w-7xl scroll-mt-0 px-3 pt-16 md:px-10 md:pt-24">
      <h2 className="px-3 text-center text-4xl leading-tight font-semibold tracking-tight md:text-6xl">
        {t.how.title}
      </h2>
      <p className="mx-auto mt-3 max-w-3xl px-3 text-center text-xl text-balance text-muted">{t.how.voice}</p>
      <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-4 md:mt-12 md:gap-6 lg:grid-cols-[repeat(2,minmax(0,1fr))]">
        <TryACall key={language} theirs={language} />
        <Translated key={`${other} translated`} theirs={other} />
      </div>
      {/* The whole call, with Mammi's side of it. */}
      <TryLink className={`${secondary} mx-auto mt-6 max-w-md`} />
    </section>
  );
}
