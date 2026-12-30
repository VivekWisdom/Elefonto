"use client";

import { useEffect } from "react";

const LOOK_MS = 30_000;

/**
 * An open page asks again when the user comes back to it, and now and then while it is in sight: a call
 * may have ended meanwhile, or they may have asked us to stop. Not while something is typed (`on`).
 */
export function useLookAgain(reload: () => void, on = true) {
  useEffect(() => {
    if (!on) return;
    const look = () => {
      if (document.visibilityState === "visible") reload();
    };
    const timer = setInterval(look, LOOK_MS);
    window.addEventListener("focus", look);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", look);
      document.removeEventListener("visibilitychange", look);
    };
  }, [reload, on]);
}
