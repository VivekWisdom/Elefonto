"use client";

import { useCallback, useEffect, useState } from "react";
import { REFUSED } from "./deactivated.ts";
import { madeUp, onTour } from "./made-up.ts";
import { asFull, type Full } from "./practice/instead.ts";
import type { Words } from "./words";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;
  /** Which problem a recording has. */
  readonly code?: unknown;

  // Written out, because the tests run this file as it is.
  constructor(status: number, detail: unknown, code?: unknown) {
    super(`HTTP ${status}`);
    this.status = status;
    this.detail = detail;
    this.code = code;
  }
}

type Ask = { method?: string; json?: unknown; body?: Blob };

/** Call our API. Sends JSON, or a recording as it is. On the tour it never reaches the server. */
export async function api<T = void>(path: string, ask: Ask = {}): Promise<T> {
  return apiHere()<T>(path, ask);
}

/**
 * `api` for the page the user is on now. Take it at the press if something else is waited for before
 * the request: by then they may be on the tour, which would refuse it, or back from it.
 */
export const apiHere = () => (onTour() ? tourApi : ownApi);

async function tourApi<T = void>(path: string, ask: Ask = {}): Promise<T> {
  const found = madeUp(path, ask.method ?? "GET");
  if (found === undefined) throw notOnTour();
  return found as T;
}

/** What a screen of the tour gets for anything but reading what was made up for it. */
const notOnTour = () => new ApiError(403, "tour");

/**
 * The same for what stands around the screens and not in them: whose space it is, the phone app and
 * "Try it". It reaches the server from the tour too, so no screen may use it. A test lists who does.
 */
export async function ownApi<T = void>(
  path: string,
  { method = "GET", json, body }: Ask = {},
): Promise<T> {
  const response = await fetch(path, {
    method,
    body: json === undefined ? body : JSON.stringify(json),
    headers: json === undefined ? undefined : { "Content-Type": "application/json" },
  });
  if (!response.ok) {
    const found = await response.json().catch(() => null);
    if (response.status === 403 && found?.detail === REFUSED) window.dispatchEvent(new Event(REFUSED));
    throw new ApiError(response.status, found?.detail, found?.code);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Fetch a sound to play. Returns a URL that the caller should revoke when done. */
export async function loadSound(path: string) {
  if (onTour()) throw notOnTour();
  const response = await fetch(path);
  if (!response.ok) {
    throw new ApiError(response.status, (await response.json().catch(() => null))?.detail);
  }
  return URL.createObjectURL(await response.blob());
}

/** The same for a sound that has to be asked for with something. Also gives the reply's headers. */
export async function askForSound(path: string, json: unknown, signal?: AbortSignal) {
  if (onTour()) throw notOnTour();
  const response = await fetch(path, {
    method: "POST",
    body: JSON.stringify(json),
    headers: { "Content-Type": "application/json" },
    signal,
  });
  if (!response.ok) {
    throw new ApiError(response.status, (await response.json().catch(() => null))?.detail);
  }
  return { url: URL.createObjectURL(await response.blob()), headers: response.headers };
}

/** What to tell the user. Recordings come back with a list of plain reasons, and a code. */
export function explain(error: unknown, otherwise: string, t: Words) {
  const limit = limitReached(error, t);
  if (limit) return limit;
  if (error instanceof ApiError && Array.isArray(error.detail)) {
    const { code } = error;
    if (code === "unreadable" || code === "length" || code === "no_consent" || code === "silent") {
      return t.record[code];
    }
    const reasons = error.detail.filter((reason) => typeof reason === "string");
    if (reasons.length) return t.record.refused(reasons.join(" "));
  }
  return otherwise;
}

/** The message when a limit was reached or their account is deactivated, or null for any other problem. */
export function limitReached(error: unknown, t: Words) {
  if (error instanceof ApiError && error.status === 403 && error.detail === REFUSED) {
    return t.deactivated.title;
  }
  const full = whyFull(error);
  return full && t.limits[full];
}

export function whyFull(error: unknown): Full | null {
  if (!(error instanceof ApiError) || error.status !== 429) return null;
  return asFull(error.detail) ?? "busy";
}

/** Without a path nothing is asked for. */
export function useLoad<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [failed, setFailed] = useState<ApiError | true | null>(null);
  const [turn, setTurn] = useState(0);

  useEffect(() => {
    if (path === null) return;
    let active = true;
    api<T>(path).then(
      (found) => {
        if (!active) return;
        setData(found);
        setFailed(null);
      },
      (error) => {
        if (!active) return;
        // The space is gone, so nothing from it may stay on the screen.
        if (error instanceof ApiError && error.status === 401) setData(null);
        setFailed(error instanceof ApiError ? error : true);
      },
    );
    return () => {
      active = false;
    };
  }, [path, turn]);

  const reload = useCallback(() => setTurn((now) => now + 1), []);
  return { data, failed, reload };
}
