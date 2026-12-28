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
    <li
      className="flex shrink-0 items-center wide:fixed wide:right-12 wide:bottom-12"
    >
      <button
        type="button"
        data-tour="elephant"
        title={words.tell.open}
        aria-expanded={open}
        aria-label={words.tell.open}
        onClick={open ? closeElephant : openElephant}
        className={`relative isolate -mt-3 flex rounded-full wide:mt-0 focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground wide:shadow-[0_4px_18px_rgb(43_33_27/0.3)] ${open ? "ring-4 ring-accent/35" : ""}`}
      >
        <LogoMark state="calm" moves={false} className="size-14 rounded-full wide:size-20" />
      </button>
    </li>
  );
}
