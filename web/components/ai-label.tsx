"use client";

import { still } from "@/lib/logo-motion";
import { Elephant } from "./logo/elephant";
import { CREAM, GREEN } from "./logo/shapes";
import { useWords } from "./screens";

/** The elephant is the AI. Here he only stands there, so nothing keeps the page busy. */
export function AiIcon({ className = "size-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 100 100" aria-hidden className={`shrink-0 rounded-full ${className}`}>
      <rect width="100" height="100" fill={GREEN} />
      <Elephant at={still("calm", 1)} receiver={CREAM} ground={GREEN} />
    </svg>
  );
}

/** So that nobody takes a call the AI makes for one of the user's own. */
export function AiLabel() {
  return (
    <span className="inline-flex max-w-full items-center gap-2 self-start rounded-full bg-accent/10 py-1 pr-3 pl-1 font-semibold text-accent">
      <AiIcon />
      {useWords().timed.rings}
    </span>
  );
}
