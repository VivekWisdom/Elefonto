"use client";

import { closeElephant, openElephant, useElephantOpen } from "@/lib/elephant-open";
import { LogoMark } from "./logo/logo-mark";
import { useMe, useWords } from "./screens";

/**
 * The one place where the elephant is told what to do: in the middle of the tabs on a phone, and at
 * the bottom right of the window on a wide screen. A press opens him, or closes him.
 */
export function ElephantButton() {
  const words = useWords();
  const open = useElephantOpen();
  if (!useMe()?.tell_stays) return null;
  return (
    // Open, he stands in the same corner on a wide screen, so his button would be under him.
    <li
      className={`flex shrink-0 items-center wide:fixed wide:right-6 wide:bottom-6 ${open ? "wide:invisible" : ""}`}
    >
      <button
        type="button"
        data-tour="elephant"
        title={words.tell.open}
        aria-expanded={open}
        aria-label={words.tell.open}
        onClick={open ? closeElephant : openElephant}
        className={`flex rounded-full focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground wide:shadow-[0_4px_18px_rgb(43_33_27/0.3)] ${open ? "ring-4 ring-accent/35" : ""}`}
      >
        <LogoMark state="calm" moves={false} className="size-12 rounded-full wide:size-16" />
      </button>
    </li>
  );
}
