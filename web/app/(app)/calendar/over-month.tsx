"use client";

import type { CSSProperties, ReactNode } from "react";
import { useWords } from "@/components/screens";

const WIDTH = 352; // 22rem
const GAP = 8;

export type Place = CSSProperties;

/** Under the pressed day, or above it in the lower half of the window, and never past its sides. */
export function beside(cell: HTMLElement): Place {
  const day = cell.getBoundingClientRect();
  const page = document.documentElement;
  const left = Math.min(
    Math.max(day.left + day.width / 2 - WIDTH / 2, GAP),
    page.clientWidth - WIDTH - GAP,
  );
  const across = { left: left + scrollX, width: WIDTH };
  const below = innerHeight - day.bottom;
  // It is placed on the page and not in the window, so it scrolls along with its day.
  return day.top > below
    ? { ...across, bottom: innerHeight - day.top - scrollY + GAP, maxHeight: day.top - 2 * GAP }
    : { ...across, top: day.bottom + scrollY + GAP, maxHeight: below - 2 * GAP };
}

/**
 * The people of one day, over the month. The browser's own popover: Escape or a press beside it
 * closes it, and the keyboard is back at the day.
 */
export function OverMonth({
  name,
  place,
  onClose,
  children,
}: {
  name: string;
  place: Place;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div
      popover="auto"
      role="dialog"
      aria-label={name}
      tabIndex={-1}
      ref={(box) => {
        if (!box?.isConnected || box.matches(":popover-open")) return;
        box.showPopover();
        box.focus({ preventScroll: true }); // the keyboard goes on from here
      }}
      onToggle={(event) => event.newState === "closed" && onClose()}
      style={place}
      className="absolute inset-auto m-0 overflow-y-auto rounded-3xl border-2 border-foreground/10 bg-background p-4 outline-none shadow-2xl shadow-foreground/30"
    >
      {children}
    </div>
  );
}

export function Close() {
  const words = useWords();
  return (
    <button
      type="button"
      aria-label={words.tell.close}
      // As Escape does it, so that the keyboard goes back to the day.
      onClick={(event) => event.currentTarget.closest<HTMLElement>("[popover]")?.hidePopover()}
      className="flex size-12 shrink-0 items-center justify-center rounded-full focus-visible:outline-4 focus-visible:outline-foreground"
    >
      <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current stroke-3">
        <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
      </svg>
    </button>
  );
}
