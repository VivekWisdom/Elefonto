"use client";

import Link from "next/link";
import { JUDGES, judgesLink } from "@/app/judges/link";
import { secondary } from "@/lib/ui";
import { boxed } from "./columns";

/** On Today in a judge's space: says that everyone is made up, and leads back to the route. Hidden
 * where the offer of the tour is, beside anything urgent. */
export function JudgesRoute() {
  return (
    <section lang="en" className={`tour-offer flex flex-col gap-3 rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed}`}>
      <h2 className="text-xl font-semibold">{judgesLink.title}</h2>
      <Link href={JUDGES} className={secondary}>
        {judgesLink.go}
      </Link>
    </section>
  );
}
