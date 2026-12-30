import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { ApiError, api } from "./api";
import type { Comes } from "./timed-calls";

/** A call at a set time that brings the user in, as the server sees it. `core/bring_in.py` decides. */

export type Brought = {
  state: "ringing" | "asking" | "free" | "pressed" | "connecting" | "did_you_talk" | "talking" | "over";
  comes: Comes;
  /** They could have talked, and it came to nothing. */
  was_free: boolean;
};

const at = (id: string) => `/api/brought/${encodeURIComponent(id)}`;

export type Room = { url: string | null; token: string | null };
export const pressJoin = (id: string) => api<Room>(`${at(id)}/join`, { method: "POST" });
export const notNow = (id: string) => api(`${at(id)}/join`, { method: "DELETE" });
export const sayTheyTalk = (id: string) => api(`${at(id)}/talked`, { method: "POST" });
export const hangUp = (id: string) => api(at(id), { method: "DELETE" });

/** Asked for before the press counts, so that nobody is put through into silence. */
export async function askForMicrophone() {
  const microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
  microphone.getTracks().forEach((track) => track.stop());
}

const watchHash = (changed: () => void) => {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
};

/** The call's ID sits after the #, as in call links. Null: not known yet. */
export const useCallId = () => useSyncExternalStore(watchHash, () => window.location.hash.slice(1), () => null);

/** Asks for one call again and again, `every` so many milliseconds. Null stops it, and so does an answer
 * after which nothing new can come (`isLast`). */
export function useLook<T>(id: string, every: number | null, isLast: (now: T) => boolean) {
  const [found, setFound] = useState<T | null>(null);
  const [failed, setFailed] = useState<ApiError | true | null>(null);
  const [turn, setTurn] = useState(0);
  const last = useRef(isLast);
  useEffect(() => {
    last.current = isLast;
  });

  useEffect(() => {
    if (every === null) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    // One question at a time, or a late answer would undo a newer one.
    const look = async () => {
      try {
        const now = await api<T>(`/api/live/${encodeURIComponent(id)}`);
        if (!active) return;
        setFound(now);
        setFailed(null);
        if (last.current(now)) return;
      } catch (error) {
        if (!active) return;
        setFailed(error instanceof ApiError ? error : true);
      }
      timer = setTimeout(look, every);
    };
    void look();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, every, turn]);

  return { found, failed, again: () => setTurn((now) => now + 1) };
}
