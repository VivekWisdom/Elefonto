"use client";

import Link from "next/link";
import { hint } from "@/lib/ui";
import { Marked } from "./marked";
import { useWords } from "./screens";

/** Beside the button that starts it, so nobody agrees without having seen it. */
export function AgreeToTerms() {
  const words = useWords();
  return (
    <p className={hint}>
      <Marked text={words.setupKept.terms}>
        {(page) => (
          <Link href="/terms" className="underline underline-offset-4">
            {page}
          </Link>
        )}
      </Marked>
    </p>
  );
}
