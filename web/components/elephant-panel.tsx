"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Exchange } from "@/app/(app)/tell-chat";
import { TellScreen } from "@/app/(app)/tell-screen";
import { useLoad } from "@/lib/api";
import { closeElephant, useElephantOpen } from "@/lib/elephant-open";
import { because, type Today } from "@/lib/today";
import { back } from "@/lib/ui";
import { Loading } from "./loading";
import { LogoMark } from "./logo/logo-mark";
import { useMe, useWords } from "./screens";

/**
 * The elephant over any page with tabs. He stays open while the user goes from page to page, or while
 * he does, and listens for the next thing after each answer. What he may do is decided as on Today.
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

  return (
    <section
      role="dialog"
      aria-label={words.tell.title}
      onKeyDown={(event) => event.key === "Escape" && closeElephant()}
      className="elephant-panel fixed inset-x-0 bottom-0 z-30 mx-auto flex max-h-[72dvh] max-w-md flex-col rounded-t-3xl border-2 border-b-0 border-foreground/15 bg-background shadow-[0_-8px_30px_rgb(43_33_27/0.18)] wide:right-6 wide:bottom-6 wide:left-auto wide:mx-0 wide:max-h-[calc(100dvh-3rem)] wide:w-104 wide:max-w-none wide:rounded-3xl wide:border-b-2"
    >
      <header className="flex items-center justify-between gap-3 px-5 pt-4">
        <LogoMark state="hello" className="size-14 rounded-full" />
        <button type="button" onClick={closeElephant} className={`${back} pl-5`}>
          {words.tell.close}
        </button>
      </header>
      {/* Outside what scrolls, so that "Done" is always seen. */}
      <p role="status" className="px-5 pt-3 text-xl font-semibold wrap-anywhere empty:hidden">
        {noted.text}
      </p>
      <div className="flex min-h-0 flex-col gap-4 overflow-y-auto overscroll-contain px-5 pt-3 pb-5">
        {data || failed ? (
          <TellScreen
            key={noted.turn}
            stays
            suggestion={suggestion ? { person: suggestion.person, why: because(suggestion, words) } : null}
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
    </section>
  );
}
