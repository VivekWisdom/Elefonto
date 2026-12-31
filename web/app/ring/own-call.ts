import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "@/lib/api";
import type { CallStatus } from "@/lib/call";
import type { CallLanguage } from "@/lib/call-languages";

/**
 * A call by link belongs to the user who made it, not to one page. Its ID stands behind the # in the
 * address, so that a reload and the page behind a notice find it again. The key never stands there: the
 * server gives it only to the browser that is signed in as that user.
 */

export type OwnCall = {
  id: string;
  host_key: string;
  person: string;
  person_id: number;
  language: CallLanguage;
  status: CallStatus;
};

const ID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
/** The server drops what the page said after seven seconds: WATCHED_FOR in worker/agent.py. */
const SAYS_MS = 4000;
const NOTICE_MAY_COME: CallStatus["state"][] = ["opening", "checking_them", "checking_me"];

function inAddress() {
  const id = typeof window === "undefined" ? "" : (window.location.hash ?? "").slice(1);
  return ID.test(id) ? id : null;
}

/** Null: this page is about no call any more. */
export function keepInAddress(id: string | null) {
  if (!id && !inAddress()) return;
  const { pathname, search } = window.location;
  window.history.replaceState(null, "", `${pathname}${search}${id ? `#${id}` : ""}`);
}

/** The call that the address speaks of. `looking` until the server has said how it stands. */
export function useOwnCall(wanted: boolean, onFound: (call: OwnCall) => void) {
  const [id, setId] = useState(() => (wanted ? inAddress() : null));
  const [failed, setFailed] = useState<ApiError | true | null>(null);
  const [gone, setGone] = useState(false);
  const [turn, setTurn] = useState(0);
  // Only for the first answer: from then on the page asks as it does for a call that it made.
  const [found] = useState(() => onFound);

  useEffect(() => {
    if (!id) return;
    let active = true;
    api<OwnCall>(`/api/calls/${id}/mine`).then(
      (call) => {
        if (!active) return;
        found(call);
        setId(null);
      },
      (error) => {
        if (!active) return;
        if (!(error instanceof ApiError) || error.status >= 500 || error.status === 401) {
          return setFailed(error instanceof ApiError ? error : true);
        }
        keepInAddress(null); // someone else's, or deleted
        setGone(true);
        setId(null);
      },
    );
    return () => {
      active = false;
    };
  }, [id, turn, found]);

  const again = useCallback(() => {
    setFailed(null);
    setTurn((now) => now + 1);
  }, []);
  return { looking: id !== null, failed, gone, again };
}

/** Tells the AI every few seconds that the user has this page in front of them, so no notice comes on top
 * of it. A page behind another window or tab says nothing. */
export function useInFront(call: { id: string; host_key: string } | null, state: CallStatus["state"]) {
  const [id, key] = [call?.id, call?.host_key];
  const says = NOTICE_MAY_COME.includes(state);
  useEffect(() => {
    if (!id || !key || !says) return;
    const say = () => {
      if (document.visibilityState !== "visible" || !document.hasFocus()) return;
      // If it is lost, there is a notice too many. That is better than one too few.
      fetch(`/api/calls/${id}/watching`, { method: "POST", headers: { "X-Host-Key": key } }).catch(() => null);
    };
    say();
    const timer = setInterval(say, SAYS_MS);
    window.addEventListener("focus", say);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", say);
    };
  }, [id, key, says]);
}

/** Leaving sooner than this is React trying the page out, not the user. */
const LEFT_MS = 500;

/**
 * Their phone rang for this call, and nobody picked up: it then says who called. The server hears of it
 * once the ring is over, or as the user leaves the page before that. `waits`: nobody has come yet.
 */
export function useRangOut(call: { id: string; host_key: string } | null, waits: boolean, ringsMs: number) {
  const [id, key] = [call?.id, call?.host_key];
  const nobody = useRef(waits);
  useEffect(() => {
    nobody.current = waits;
  });
  useEffect(() => {
    if (!id || !key) return;
    const since = Date.now();
    let said = false;
    const say = () => {
      if (said || !nobody.current || Date.now() - since < LEFT_MS) return;
      said = true;
      const headers = { "X-Host-Key": key };
      // It has to go out although the page is closing. If it is lost, their phone says nothing.
      fetch(`/api/calls/${id}/rang-out`, { method: "POST", headers, keepalive: true }).catch(() => null);
    };
    const timer = setTimeout(say, ringsMs);
    window.addEventListener("pagehide", say);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("pagehide", say);
      say();
    };
  }, [id, key, ringsMs]);
}
