"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Exchange } from "@/app/(app)/tell-chat";
import { TellScreen } from "@/app/(app)/tell-screen";
import { useLoad } from "@/lib/api";
import { closeElephant, useElephantOpen } from "@/lib/elephant-open";
import { because, type Today } from "@/lib/today";
import { back } from "@/lib/ui";
import { LiveElephant } from "./live-elephant";
import { Loading } from "./loading";
import { useMe, useWords } from "./screens";

/**
 * The elephant over any page with tabs. He stays open while the user goes from page to page, or while
 * he does, and listens for the next thing after each answer. What he may do is decided as on Today.
 *
 * He is one line above his button while he listens, and only as tall as his answer after that, so that
 * the page stays in sight. How his answers shrink there, and his button's glow, are in globals.css.
 */
export function ElephantPanel() {
  const open = useElephantOpen();
  const may = useMe()?.tell_stays;
  // On a page without tabs, as in a call, he is gone and stays gone.
  useEffect(() => closeElephant, []);
  return open && may ? <Panel /> : null;
}

function Panel() {
  const words = useWords();
  const router = useRouter();
  const { data, failed } = useLoad<Today>("/api/today");
  const [chat, setChat] = useState<Exchange[]>([]); // goes when he is closed
  const [noted, setNoted] = useState<{ text?: string; turn: number }>({ turn: 0 });
  const suggestion = data?.suggestion;
  const live = useMe()?.tell_live;
  const [apart, setApart] = useState(false); // no live talk now, so one sentence at a time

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
        {/* Outside what scrolls, so that "Done" is always seen. */}
        <p
          role="status"
          className="pt-3 pl-4 text-lg font-semibold wrap-anywhere empty:hidden"
        >
          {noted.text}
        </p>
        <div className="flex min-h-0 flex-col gap-4 overflow-y-auto overscroll-contain py-2 pl-4">
          {live && !apart ? (
            <LiveElephant onClose={closeElephant} onFailed={() => setApart(true)} />
          ) : data || failed ? (
            <TellScreen
              key={noted.turn}
              stays
              suggestion={
                suggestion ? { person: suggestion.person, why: because(suggestion, words) } : null
              }
              chat={chat}
              onChat={setChat}
              onClose={(text) => {
                if (!text) router.push("/");
                setNoted(({ turn }) => ({ text, turn: turn + 1 }));
              }}
            />
          ) : (
            <Loading />
          )}
        </div>
      </div>
    </section>
  );
}
