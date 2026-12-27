"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type Full, insteadOfLive } from "@/lib/practice/instead";
import { CALL_LANGUAGE } from "@/lib/call-languages";
import { primary, secondary } from "@/lib/ui";
import { useScreenLanguage, useWords } from "./screens";

/**
 * To the recorded practice call. It stands below whatever turned someone away, so that nobody is left
 * with only an error: that call needs no space, no microphone and no answer from the API.
 */
export function TryLink({ className = secondary, full }: { className?: string; full?: Full | null }) {
  const t = useWords();
  if (usePathname() === "/try") return null;
  return (
    <Link href={full ? insteadOfLive(full) : "/try"} className={className}>
      {t.practice.tryIt}
    </Link>
  );
}

/**
 * The main button for someone without a space: the recorded call. It says on the button itself that
 * the call is made up. `TryIt`, which opens a space, comes after it.
 */
export function TryMammi({ className = "" }: { className?: string }) {
  const { practice: t } = useWords();
  const { them } = CALL_LANGUAGE[useScreenLanguage()];
  return (
    <Link href="/try" className={`${primary} flex-col text-balance ${className}`}>
      <span className="leading-tight">{t.title(them)}</span>
      <span className="text-base leading-snug font-normal">{t.noAccount}</span>
    </Link>
  );
}
