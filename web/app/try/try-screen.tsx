"use client";

import Link from "next/link";
import { Footer } from "@/components/footer";
import { GoogleSignIn } from "@/components/keep-space";
import { Languages } from "@/components/landing/languages";
import { Wordmark } from "@/components/logo/wordmark";
import { PracticeCall } from "@/components/practice/practice-call";
import { remember, useChosenLanguage, useMe, useWords } from "@/components/screens";
import { TryIt } from "@/components/try-it";
import type { Full } from "@/lib/practice/instead";
import { htmlLang, type Language, LANGUAGES } from "@/lib/languages";
import { hint, primary } from "@/lib/ui";

/** `full` says why there was no live call for them, and `first` which language to start with. */
export function TryScreen({ full, first }: { full?: Full; first?: Language }) {
  const words = useWords();
  const me = useMe();
  const chosen = useChosenLanguage();
  return (
    <>
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-4 px-5 pt-3 pb-6 lg:max-w-5xl lg:px-10">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <Link href="/" className="rounded-lg focus-visible:outline-4 focus-visible:outline-foreground">
            <Wordmark className="h-9 md:h-12" />
          </Link>
          {/* Whoever has a space has theirs in Settings. */}
          {!me && (
            <Languages
              label={words.choice.label}
              value={chosen}
              onChoose={remember}
              className="flex min-h-12 items-center gap-1.5 rounded-full border-2 border-foreground/20 px-3 text-lg font-semibold"
            >
              <span aria-hidden lang={htmlLang(chosen)}>
                {LANGUAGES[chosen].own}
              </span>
            </Languages>
          )}
        </header>
        <PracticeCall
          full={full}
          first={first}
          next={
            me ? (
              <Link href={me.setup_step === "done" ? "/people/new" : "/setup"} className={primary}>
                {me.setup_step === "done" ? words.today.addReal : words.today.finishSetup}
              </Link>
            ) : (
              <>
                <p className={hint}>{words.welcome.kept}</p>
                <TryIt to="/" main />
                <GoogleSignIn />
              </>
            )
          }
        />
      </main>
      <Footer words={words} />
    </>
  );
}
