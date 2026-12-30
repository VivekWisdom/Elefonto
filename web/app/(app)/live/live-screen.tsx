"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Column, Columns, middle, sheet } from "@/components/columns";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useWords } from "@/components/screens";
import { ApiError, api } from "@/lib/api";
import { type Brought, useCallId } from "@/lib/brought";
import { primary, secondary, title } from "@/lib/ui";
import { BroughtCall } from "./brought-call";

type Live = {
  /** joining: the user pressed, and their phone should ring. missed: it didn't work. */
  state: "on" | "joining" | "missed" | "over";
  name: string;
  person_id: number;
  can_join: boolean;
  /** They may need help: the alert, which has everything to do now. */
  help: string | null;
  /** A call that the AI placed at a set time, to bring the user in. Then only this counts. */
  brings?: Brought | null;
  /** A call that the user made by link. Its own page has no menu, which would end it. */
  by_link?: boolean;
  /** They could have talked there, and it came to nothing. */
  was_free?: boolean;
};

const POLL_MS = 3000;
/** After a call it is checked once more for an emergency, so the page looks a while longer. */
const STILL_LOOKS_MS = 3 * 60_000;

/** Someone is on the phone with the AI right now. The call's ID sits after the #, as in call links. */
export function LiveScreen() {
  const id = useCallId();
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
  const over = live?.state === "over";
  const helpId = live?.help;

  useEffect(() => {
    // A plain load, because the other page reads its ID from the address.
    if (helpId) window.location.replace(`/help#${helpId}`);
  }, [helpId]);
  const itsPage = live?.by_link && !over && !helpId;
  useEffect(() => {
    if (itsPage) window.location.replace(`/ring#${encodeURIComponent(id)}`);
  }, [itsPage, id]);

  useEffect(() => {
    if (refused || helpId || itsPage) return;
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
    const enough = over ? setTimeout(() => clearInterval(timer), STILL_LOOKS_MS) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
      clearTimeout(enough);
    };
  }, [path, turn, refused, over, helpId, itsPage]);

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

  if (helpId || itsPage) return <Loading />;

  const gone = refused && failed.status !== 401;
  if (!live && !gone) {
    if (!failed) return <Loading />;
    return <LoadFailed error={failed} onRetry={() => setTurn((now) => now + 1)} />;
  }

  if (live?.brings && !gone) {
    const next = () => setTurn((now) => now + 1);
    return <BroughtCall id={id} name={live.name} personId={live.person_id} brought={live.brings} onChange={next} />;
  }

  if (!live || gone || live.state === "over") {
    // Without a call of theirs, or after one by link, there is no summary to promise.
    const promised = live && !gone && !live.by_link;
    const free = !gone && live?.was_free ? live : null;
    return (
      <div className={middle} aria-live="polite">
        <Columns>
          <Column>
            <div className={`flex flex-col gap-4 ${sheet}`}>
              <h1 className={title}>
                {free ? words.bringIn.wasFree(free.name) : promised ? t.over : words.ring.ended}
              </h1>
              {free && <p className="text-2xl">{words.bringIn.overText}</p>}
            </div>
          </Column>
          <Column>
            {free && (
              <Link href={`/ring?person=${free.person_id}`} className={primary}>
                {words.ring.callNow}
              </Link>
            )}
            {live && (
              <Link href={`/people/${live.person_id}`} className={secondary}>
                {live.name}
              </Link>
            )}
          </Column>
        </Columns>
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
    <div className={middle}>
      <Columns>
        <Column>
          <div className={`flex flex-col gap-4 ${sheet}`}>
            <h1 className={title}>{t.title(live.name)}</h1>
            {/* Always there, so that a screen reader notices when it gets its text. */}
            <p ref={status} tabIndex={-1} aria-live="polite" className="text-2xl outline-none">
              {line}
            </p>
          </div>
        </Column>
        <Column>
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
        </Column>
      </Columns>
    </div>
  );
}
