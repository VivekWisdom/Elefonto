"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { hosting } from "@/lib/family/kept";
import { hint } from "@/lib/ui";
import { Chevron } from "./chevron";
import { boxed } from "./columns";
import { useMe, useWords } from "./screens";

const never = () => () => {};

/** The way to a call for the whole family. Nothing speaks of it while there are none. */
export function FamilyCallLine() {
  const t = useWords().familyCall;
  const me = useMe();
  const open = useSyncExternalStore(never, () => hosting() !== null, () => false);
  if (!me?.can_family_call) return null;
  return (
    <Link
      href="/people/family"
      className={`flex min-h-16 items-center gap-4 rounded-2xl border-2 border-foreground/20 px-5 py-3 focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground ${boxed}`}
    >
      <svg viewBox="0 0 24 24" aria-hidden className="size-9 shrink-0 fill-none stroke-accent stroke-2" strokeLinecap="round">
        <circle cx="12" cy="8" r="3" />
        <circle cx="4.5" cy="10" r="2" />
        <circle cx="19.5" cy="10" r="2" />
        <path d="M6.5 19c0-3 2.5-5 5.5-5s5.5 2 5.5 5M1.5 17c0-1.8 1.2-3 3-3M22.5 17c0-1.8-1.2-3-3-3" />
      </svg>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="text-xl font-semibold">{open ? t.open : t.title}</span>
        {!open && <span className={hint}>{t.short}</span>}
      </span>
      <Chevron />
    </Link>
  );
}
