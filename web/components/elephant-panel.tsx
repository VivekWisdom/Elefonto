"use client";

import { useEffect, useState } from "react";
import { limitReached } from "@/lib/api";
import { closeElephant, useElephantOpen } from "@/lib/elephant-open";
import { back, quiet } from "@/lib/ui";
import { LiveElephant } from "./live-elephant";
import { useMe, useWords } from "./screens";

/**
 * The elephant over any page with tabs. He stays open while the user goes from page to page, or while
 * he does. There is only the live talk: if none can begin, he says so and never turns into another.
 *
 * He is one line above his button while he listens, and only as tall as his answer after that, so that
 * the page stays in sight. His button's glow is in globals.css.
 */
export function ElephantPanel() {
  const open = useElephantOpen();
  const may = useMe()?.tell_live;
  // On a page without tabs, as in a call, he is gone and stays gone.
  useEffect(() => closeElephant, []);
  return open && may ? <Panel /> : null;
}

function Panel() {
  const words = useWords();
  const [talk, setTalk] = useState(1); // another one for each "Try again"
  const [failed, setFailed] = useState<{ talk: number; limit: string | null }>();

  return (
    <section
      role="dialog"
      aria-label={words.tell.title}
      onKeyDown={(event) => event.key === "Escape" && closeElephant()}
      className="elephant-panel absolute inset-x-2 bottom-full z-30 mx-auto mb-2 flex max-h-[42dvh] max-w-md flex-row-reverse rounded-3xl border-2 border-foreground/15 bg-background shadow-[0_4px_24px_rgb(43_33_27/0.22)] wide:fixed wide:inset-x-auto wide:right-12 wide:bottom-36 wide:mx-0 wide:mb-0 wide:max-h-[min(26rem,60dvh)] wide:w-88"
    >
      <header className="flex shrink-0 items-start justify-between gap-3 p-1.5">
        <button
          type="button"
          onClick={closeElephant}
          className={`${back} min-w-12 justify-center p-0!`}
        >
          <svg
            viewBox="0 0 24 24"
            aria-hidden
            className="size-6 fill-none stroke-current stroke-3"
          >
            <path d="M6 6l12 12M18 6 6 18" strokeLinecap="round" />
          </svg>
          <span className="sr-only">{words.tell.close}</span>
        </button>
      </header>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col justify-center">
        <div className="flex min-h-0 flex-col gap-4 overflow-y-auto overscroll-contain py-2 pl-4">
          {failed?.talk === talk ? (
            <div role="alert" className="flex flex-col items-start gap-1 text-lg">
              <p>{failed.limit ?? words.ring.didntGoThrough}</p>
              <button type="button" onClick={() => setTalk(talk + 1)} className={quiet}>
                {words.tryAgain}
              </button>
            </div>
          ) : (
            <LiveElephant key={talk} onClose={closeElephant} onFailed={(error) => setFailed({ talk, limit: limitReached(error, words) })} />
          )}
        </div>
      </div>
    </section>
  );
}
