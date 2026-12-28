"use client";

import Link from "next/link";
import { Fold } from "@/components/fold";
import { MoreWays } from "@/components/practice/more-ways";
import { PracticeCall } from "@/components/practice/practice-call";
import { useWords } from "@/components/screens";
import { primary, quiet, secondary } from "@/lib/ui";
import type { StepProps } from "./setup-screen";

/**
 * What the app does, shown by a call: the recorded one, so that nobody needs a microphone or a free
 * line for it. Someone who opened their space after that call starts at the next step.
 */
export function How({ me, next }: StepProps) {
  const words = useWords();
  return (
    <PracticeCall
      offered={me.call_languages}
      next={
        <button type="button" onClick={next} className={primary}>
          {words.next}
        </button>
      }
      others={
        <>
          <MoreWays
            me={me}
            live={(text) => <Link href="/ring?setup=1&way=live" className={secondary}>{text}</Link>}
            both={(text) => (
              <Link href="/ring?setup=1&way=both" className={`${quiet} flex items-center justify-center`}>
                {text}
              </Link>
            )}
          />
          {/* The one thing that the call doesn't show. */}
          <Fold title={words.how.link}>
            <p className="text-xl">{words.how.linkText}</p>
          </Fold>
        </>
      }
    />
  );
}
