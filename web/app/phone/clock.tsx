"use client";

import { useEffect, useState } from "react";
import { lasted } from "@/lib/phones";

/** How long the two have been talking. Not read aloud, or it would talk over them. */
export function Clock({ since }: { since: number }) {
  const [now, setNow] = useState(since);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <p aria-hidden className="text-3xl font-semibold text-muted tabular-nums">
      {lasted(now - since)}
    </p>
  );
}
