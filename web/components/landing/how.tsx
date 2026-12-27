"use client";

import { en } from "@/lib/words/en";
import { useChosenLanguage } from "../screens";
import { Translated } from "./translated";
import { TryACall } from "./try-a-call";

/**
 * How it works, in the language chosen at the top of the page: all in English, or in the chosen one
 * with the English below it. A translated call needs two languages, so with English the other one
 * there is Hindi.
 */
export function HowItWorks({ inside }: { inside?: boolean }) {
  const chosen = useChosenLanguage();
  const other = chosen === "en" ? "hi" : chosen;

  return (
    <section id="how-it-works" className="mx-auto w-full max-w-7xl scroll-mt-0 px-3 pt-16 md:px-10 md:pt-24">
      <div className="px-3 text-center">
        <h2 className="text-4xl leading-tight font-semibold tracking-tight md:text-6xl">How it works</h2>
        {(chosen !== "en" || !inside) && (
          <p className="mt-3 text-xl text-balance text-muted">
            {chosen === "en"
              ? "Choose your language at the top to see it in that one."
              : `In ${en.callLanguages[chosen]}, with the English below it.`}
          </p>
        )}
      </div>
      <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-4 md:mt-12 md:gap-6 lg:grid-cols-[repeat(2,minmax(0,1fr))]">
        <TryACall key={chosen} theirs={chosen} />
        <Translated key={`${other} translated`} theirs={other} />
      </div>
    </section>
  );
}
