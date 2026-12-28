"use client";

import { closeElephant, openElephant, useElephantOpen } from "@/lib/elephant-open";
import { LogoMark } from "./logo/logo-mark";
import { useMe, useWords } from "./screens";

/** In the menu of every page with tabs: opens the elephant over the page, or closes him. */
export function ElephantButton() {
  const words = useWords();
  const open = useElephantOpen();
  if (!useMe()?.tell_stays) return null;
  return (
    <li className="flex shrink-0 items-center wide:-order-1 wide:mb-3">
      <button
        type="button"
        data-tour="elephant"
        aria-expanded={open}
        aria-label={words.tell.open}
        onClick={open ? closeElephant : openElephant}
        className={`flex items-center rounded-full focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground wide:min-h-13 wide:w-full wide:gap-3 wide:border-2 wide:py-1 wide:pr-4 wide:pl-1.5 wide:text-left wide:text-lg wide:leading-tight wide:font-semibold ${
          open ? "wide:border-accent wide:bg-accent/10" : "wide:border-foreground/20 wide:bg-white"
        }`}
      >
        <LogoMark state="calm" moves={false} className="size-12 rounded-full wide:size-10" />
        <span aria-hidden className="hidden min-w-0 wide:block">
          {words.tell.open}
        </span>
      </button>
    </li>
  );
}
