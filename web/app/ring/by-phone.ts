"use client";

import { useEffect, useRef } from "react";
import { ApiError, api } from "@/lib/api";
import type { CallStatus } from "@/lib/call";
import type { Words } from "@/lib/words";

/**
 * The first part of a call for which their phone rings through our own line or on WhatsApp, in place of
 * sending a link: the AI gets ready, then it rings. Once they have picked up, it is a call like any other.
 */

type Text = [string, string?];

/** Before anybody has picked up. */
export const isBefore = (state: CallStatus["state"]) =>
  state === "waiting" || state === "ready" || state === "ringing";

/** If the AI never comes, nothing rings, and the page doesn't wait for ever. */
const AI_COMES_MS = 60_000;

/** What only such a call has to say. Null: the usual words fit. */
export function phoneText({ state, outcome }: CallStatus, person: string, words: Words): Text | null {
  const { phones: t, ring, timed } = words;
  if (state === "waiting" || state === "ready") return [t.gettingReady, t.gettingReadyText];
  if (state === "ringing") return [ring.phoneRinging, ring.keepOpen];
  if (state !== "ended") return null;
  switch (outcome) {
    case "line_busy":
      return [timed.busy];
    case "not_picked_up":
      return [timed.no_answer];
    case "not_reachable":
      return [t.notReachable, t.notReachableText];
    case "hung_up":
      return [t.hungUp];
    case "not_placed":
      return [timed.failed];
    case "gave_up":
      return [t.gaveUp];
    case "page_left":
      return [ring.ended, t.leftPage];
    case "wrong_person": // there is no link that somebody else could have
      return [ring.wrongPerson(person)];
    default:
      return null;
  }
}

type Dial = {
  /** The call to ring for, or null for a call by link. */
  id: string | null;
  state: CallStatus["state"];
  /** It may be ringing from now on, so the page remembers the call. */
  onRing: () => void;
  onFail: (reason: unknown) => void;
};

/** Lets their phone ring, once for each call, as soon as the AI says that it is ready. */
export function useDial({ id, state, onRing, onFail }: Dial) {
  const rung = useRef<string | null>(null);
  const then = useRef({ onRing, onFail });
  useEffect(() => {
    then.current = { onRing, onFail };
  });

  useEffect(() => {
    if (!id || state !== "ready" || rung.current === id) return;
    rung.current = id;
    then.current.onRing();
    api(`/api/calls/${id}/dial`, { method: "POST", json: {} }).catch((reason) => {
      // Without an answer it may be ringing. It is never sent again: the state of the call tells.
      if (reason instanceof ApiError) then.current.onFail(reason);
    });
  }, [id, state]);

  useEffect(() => {
    if (!id || state !== "waiting") return;
    const timer = setTimeout(() => then.current.onFail(null), AI_COMES_MS);
    return () => clearTimeout(timer);
  }, [id, state]);
}

/** The phone stops ringing, or never begins. Once somebody has picked up, this does nothing. */
export const stopRinging = (id: string) =>
  api(`/api/calls/${id}/dial`, { method: "DELETE" }).then(
    () => true,
    (reason) => !(reason instanceof ApiError && reason.detail === "picked_up"),
  );
