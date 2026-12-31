"use client";

import Link from "next/link";
import { useMe, useWords } from "./screens";

/** Above every page with tabs, for an account that the owner of the app deactivated. The server refuses
 * what they can't do, so nothing is hidden here: this says why it doesn't work. */
export function Deactivated() {
  const t = useWords().deactivated;
  if (!useMe()?.deactivated) return null;
  return (
    <section role="status" className="flex flex-col gap-2 border-l-4 border-danger pl-4">
      <p className="text-xl font-semibold">{t.title}</p>
      <p className="text-lg">{t.body}</p>
      <Link
        href="/settings"
        className="self-start text-lg font-semibold underline underline-offset-4 focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground"
      >
        {t.write}
      </Link>
    </section>
  );
}
