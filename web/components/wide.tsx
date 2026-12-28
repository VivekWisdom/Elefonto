"use client";

import { createContext, useContext, useSyncExternalStore } from "react";

const Inside = createContext(false);
const SIZE = "(width >= 64rem)"; // the same as `wide:` in globals.css

/** Around the pages with tabs. The tour shows the same screens without it, so they stay narrow. */
export function WidePages({ children }: { children: React.ReactNode }) {
  return <Inside value={true}>{children}</Inside>;
}

function watch(changed: () => void) {
  const size = matchMedia(SIZE);
  size.addEventListener("change", changed);
  return () => size.removeEventListener("change", changed);
}

/** For what the style sheet can't decide alone, such as asking the server for more. */
export function useWide() {
  const wide = useSyncExternalStore(watch, () => matchMedia(SIZE).matches, () => false);
  return useContext(Inside) && wide;
}
