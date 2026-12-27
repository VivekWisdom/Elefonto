import { useEffect } from "react";
import { ownApi } from "@/lib/api";
import type { Incoming } from "@/lib/direct";
import type { Me } from "@/lib/people";
import { someoneNeedsThem } from "@/lib/tour";

type Answers = Parameters<typeof someoneNeedsThem>;

const RING_MS = 10_000; // as often as the other pages ask who rings
const HELP_EVERY = 3; // and every third time whether someone may need help

/**
 * The tour shows nothing of the user's own, but must not hide it either: when someone rings them or
 * may need help, `leave` takes them to Today, which shows it. Reads only, and only with a space.
 */
export function useRealLife(me: Me | null, leave: () => void) {
  useEffect(() => {
    if (!me) return;
    let active = true;
    let turn = 0;
    const ask = <T,>(path: string) => ownApi<T>(path).catch(() => null); // the next one catches up

    async function look(all: boolean) {
      if (document.visibilityState !== "visible") return;
      const calls = me!.signed_in || me!.has_line;
      const [ring, today, line] = await Promise.all([
        me!.signed_in ? ask<Incoming>("/api/direct") : null,
        all ? ask<Answers[1]>("/api/today") : null,
        all && calls ? ask<Answers[2]>("/api/line/calls") : null,
      ]);
      if (active && someoneNeedsThem(ring, today, line)) leave();
    }
    const now = () => void look(true);

    now();
    const timer = setInterval(() => void look(++turn % HELP_EVERY === 0), RING_MS);
    document.addEventListener("visibilitychange", now);
    navigator.serviceWorker?.addEventListener("message", now); // from our notification
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", now);
      navigator.serviceWorker?.removeEventListener("message", now);
    };
  }, [me, leave]);
}
