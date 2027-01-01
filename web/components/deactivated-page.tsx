"use client";

import Link from "next/link";
import { useLoad } from "@/lib/api";
import { useLookAgain } from "@/lib/look-again";
import { because, type Today } from "@/lib/today";
import { heading, quiet, title } from "@/lib/ui";
import { About } from "./about";
import { alone, Named, Side } from "./alone";
import { DeleteEverything } from "./delete-everything";
import { KeepSpace } from "./keep-space";
import { LongCallsNow } from "./long-calls-now";
import { OnTheLineNow, OnTheLineSaid, useOnTheLine } from "./on-the-line";
import { OtherCalls } from "./other-calls";
import { LanguageChoice, useMe, useWords } from "./screens";

/** All that is left of the app: why, who may need help, writing to us, signing out and deleting. */
export function DeactivatedPage() {
  const words = useWords();
  const t = words.deactivated;
  const me = useMe();
  return (
    <main className={`${alone} gap-8 px-6 py-8`}>
      <div className="contents [main:has([data-urgent])_&]:hidden">
        <Named />
      </div>
      <Alerts />
      <div className="flex min-w-0 flex-col gap-4">
        <h1 className={title}>{t.title}</h1>
        <p className="text-xl">{t.body}</p>
        <p className="text-xl font-semibold">{t.write}</p>
        <About />
      </div>
      <Side>
        <LanguageChoice />
        {me && <KeepSpace me={me} />}
        <p className="flex flex-wrap justify-center gap-x-8">
          <Link href="/privacy" className={`${quiet} flex items-center`}>
            {words.voice.privacy}
          </Link>
          <Link href="/terms" className={`${quiet} flex items-center`}>
            {words.voice.terms}
          </Link>
        </p>
        <DeleteEverything />
      </Side>
    </main>
  );
}

/** What Today would say first. Nothing here rings anybody: 112 and their own phone do. */
function Alerts() {
  const words = useWords();
  const onTheLine = useOnTheLine();
  const { data, reload } = useLoad<Today>("/api/today");
  useLookAgain(reload);
  const found = data?.suggestion;
  return (
    <>
      <OnTheLineSaid help={onTheLine.help} on={[]} />
      <div className="flex flex-col gap-4 empty:hidden lg:col-span-2">
        {found?.reason === "emergency" && (
          <section data-urgent className="flex flex-col gap-2 rounded-2xl border-2 border-danger px-5 py-4">
            <h2 className={`${heading} wrap-anywhere text-danger`}>{words.today.mayNeedHelp(found.person.name)}</h2>
            <p className="text-xl">{because(found, words)}</p>
          </section>
        )}
        <OnTheLineNow people={onTheLine.help} />
        <OtherCalls>{({ urgent }) => urgent}</OtherCalls>
        <LongCallsNow />
      </div>
    </>
  );
}
