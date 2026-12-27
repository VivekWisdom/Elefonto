"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { secondary } from "@/lib/ui";
import { useWords } from "./screens";

/**
 * To the recorded practice call. It stands below whatever turned someone away, so that nobody is left
 * with only an error: that call needs no space, no microphone and no answer from the API.
 */
export function TryLink({ className = secondary }: { className?: string }) {
  const t = useWords();
  if (usePathname() === "/try") return null;
  return (
    <Link href="/try" className={className}>
      {t.practice.tryIt}
    </Link>
  );
}
