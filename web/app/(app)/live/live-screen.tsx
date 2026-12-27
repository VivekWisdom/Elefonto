"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useWords } from "@/components/screens";
import { ApiError, api } from "@/lib/api";
import { primary, secondary, title } from "@/lib/ui";

type Live = {
  /** joining: the user pressed, and their phone should ring. missed: it didn't work. */
  state: "on" | "joining" | "missed" | "over";
  name: string;
  person_id: number;
  can_join: boolean;
};

const POLL_MS = 3000;

const watchHash = (changed: () => void) => {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
};

/** Someone is on the phone with the AI right now. The call's ID sits after the #, as in call links. */
export function LiveScreen() {
  const id = useSyncExternalStore(watchHash, () => window.location.hash.slice(1), () => null);
  return id === null ? <Loading /> : <Call key={id} id={id} />;
}

function Call({ id }: { id: string }) {
  const words = useWords();
  const t = words.live;
  const [live, setLive] = useState<Live | null>(null);
  const [failed, setFailed] = useState<ApiError | true | null>(null);
  const [turn, setTurn] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notSent, setNotSent] = useState(false);
  const status = useRef<HTMLParagraphElement>(null);
  const path = `/api/live/${encodeURIComponent(id)}`;
  // Not this user's, or taken away after a day. Without a space there is nothing to ask for.
  const refused = failed instanceof ApiError && failed.status < 500;
  const done = refused || live?.state === "over";

  useEffect(() => {
    if (done) return;
    let active = true;
    const look = () =>
      api<Live>(path).then(
        (found) => {
          if (!active) return;
          setLive(found);
          setFailed(null);
        },
        (error) => active && setFailed(error instanceof ApiError ? error : true),
      );
    void look();
    const timer = setInterval(look, POLL_MS);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [path, turn, done]);

  async function join() {
    setBusy(true);
    setNotSent(false);
    try {
      await api(`${path}/join`, { method: "POST" });
      setLive((now) => now && { ...now, state: "joining", can_join: false });
      status.current?.focus(); // the button is gone
    } catch {
      setNotSent(true);
    } finally {
      setBusy(false);
      setTurn((now) => now + 1); // an older answer can't bring the button back
    }
  }

  const gone = refused && failed.status !== 401;
  if (!live && !gone) {
    if (!failed) return <Loading />;
    return <LoadFailed error={failed} onRetry={() => setTurn((now) => now + 1)} />;
  }

  if (!live || gone || live.state === "over") {
    return (
      <div className="flex flex-1 flex-col justify-center gap-8" aria-live="polite">
        <h1 className={title}>{t.over}</h1>
        {live && (
          <Link href={`/people/${live.person_id}`} className={secondary}>
            {live.name}
          </Link>
        )}
      </div>
    );
  }

  const line =
    live.state === "joining"
      ? t.joining
      : live.state === "missed"
        ? t.missed
        : live.can_join
          ? null
          : t.ringBack;

  return (
    <div className="flex flex-1 flex-col justify-center gap-8">
      <div className="flex flex-col gap-4">
        <h1 className={title}>{t.title(live.name)}</h1>
        {/* Always there, so that a screen reader notices when it gets its text. */}
        <p ref={status} tabIndex={-1} aria-live="polite" className="text-2xl outline-none">
          {line}
        </p>
      </div>
      {live.can_join && (
        <button type="button" onClick={join} disabled={busy} className={primary}>
          {t.join}
        </button>
      )}
      {notSent && (
        <p role="alert" className="text-xl text-danger">
          {words.ring.didntGoThrough}
        </p>
      )}
    </div>
  );
}
