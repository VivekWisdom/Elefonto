"use client";

import { Analytics } from "@vercel/analytics/next";
import { useSelectedLayoutSegments } from "next/navigation";
import { Suspense } from "react";
import { isCounted, withoutCodes } from "@/lib/visits";

function OfThisPage() {
  const [folder = null] = useSelectedLayoutSegments(); // with the groups, such as "(app)"
  return isCounted(folder) ? <Analytics beforeSend={withoutCodes} /> : null;
}

/** Counts visits to the pages that are open to everyone, with Vercel. `/privacy` says so. */
export function Visits() {
  return (
    <Suspense fallback={null}>
      <OfThisPage />
    </Suspense>
  );
}
