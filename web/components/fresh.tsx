"use client";

import { useRouter } from "next/navigation";
import { Fragment, useEffect, useRef } from "react";

let first = true;
/** Whether this is the page that the browser itself opened. That one starts at the top without help. */
function openedByBrowser() {
  if (!first) return false;
  first = false;
  const [opened] = performance.getEntriesByType("navigation"); // the landing page may have been before it
  return Boolean(opened) && new URL(opened.name).pathname === window.location.pathname;
}

/**
 * Next keeps visited pages alive but hidden, with everything typed and opened in them.
 * This starts a page afresh on each visit. Back and forward still find it as it was.
 */
export function Fresh({ children }: { children: React.ReactNode }) {
  return (
    <Fragment key={useRouter().bfcacheId}>
      <Top />
      {children}
    </Fragment>
  );
}

/**
 * Where a keyboard starts on a page that was opened from another one. What was pressed there is
 * hidden by then, and the browser went on from its place: out of the page, past all of the new one.
 */
function Top() {
  const top = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (openedByBrowser()) return;
    let frame = 0;
    const until = performance.now() + 3000; // the page may still be hidden until its words are here
    const start = () => {
      const now = document.activeElement;
      if (now && now !== document.body && now.checkVisibility()) return; // the page has chosen a place
      top.current?.focus({ preventScroll: true });
      if (document.activeElement !== top.current && performance.now() < until) frame = requestAnimationFrame(start);
    };
    frame = requestAnimationFrame(start);
    return () => cancelAnimationFrame(frame);
  }, []);
  return <span ref={top} tabIndex={-1} className="absolute outline-none" />;
}
