"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { alone, Named, Side } from "@/components/alone";
import { LogoMark } from "@/components/logo/logo-mark";
import type { End } from "@/lib/family/call";
import type { Closed } from "@/lib/family/room";
import type { FamilyWords } from "@/lib/family/words";
import { primary, quiet, title } from "@/lib/ui";

type Why = Closed | End | "oldBrowser";

/** What each says, and whether there is any use in trying again. */
function said(t: FamilyWords, why: Why, host: boolean): { headline: string; about: string; again?: string } {
  switch (why) {
    case "over":
      return { headline: t.over, about: t.overAbout };
    case "ended":
      return { headline: t.ended, about: t.endedAbout };
    case "out":
      return { headline: t.out, about: t.outAbout };
    case "full":
      return { headline: t.full, about: t.fullAbout, again: t.tryAgain };
    case "busy":
      return { headline: t.busy, about: t.busyAbout, again: t.tryAgain };
    case "oldBrowser":
      return { headline: t.oldBrowser, about: t.oldBrowserAbout };
    case "left":
      return { headline: t.left, about: t.leftAbout, again: t.comeBack };
    case "elsewhere":
      return { headline: t.elsewhere, about: t.leftAbout, again: host ? undefined : t.comeBack };
    case "lost":
      return { headline: t.lost, about: t.failedAbout, again: t.comeBack };
    case "failed":
      return { headline: t.failed, about: t.failedAbout, again: t.tryAgain };
  }
}

/** Before a call that can't be, and after one. It always says what they can do now. */
export function NoWayIn({
  words: t,
  why,
  host,
  onAgain,
}: {
  words: FamilyWords;
  why: Why;
  host: boolean;
  onAgain: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const top = useRef<HTMLHeadingElement>(null);
  const { headline, about, again } = said(t, why, host);

  // What was pressed is gone, so the keyboard and a screen reader go on here.
  useEffect(() => top.current?.focus(), []);

  return (
    <main className={`${alone} justify-center gap-6 px-6 py-10`}>
      <Named mark />
      <div className="contents lg:flex lg:flex-col lg:gap-6">
        <LogoMark
          state={why === "left" || why === "ended" ? "goodbye" : "calm"}
          className="size-28 self-center lg:self-start"
        />
        <h1 ref={top} tabIndex={-1} className={`${title} text-center outline-none lg:text-left`}>
          {headline}
        </h1>
        <p className="text-center text-2xl text-muted lg:text-left">{about}</p>
      </div>
      <Side>
        {again && (
          <button type="button" onClick={onAgain} className={primary}>
            {again}
          </button>
        )}
        {why === "oldBrowser" && (
          <button
            type="button"
            className={primary}
            onClick={() =>
              void navigator.clipboard?.writeText(window.location.href).then(
                () => setCopied(true),
                () => null,
              )
            }
          >
            {copied ? t.copied : t.copyLink}
          </button>
        )}
        {host && (
          <Link href="/people/family" className={`${quiet} flex items-center justify-center`}>
            {t.toApp}
          </Link>
        )}
      </Side>
    </main>
  );
}
