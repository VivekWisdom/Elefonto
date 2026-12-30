"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, useLoad } from "@/lib/api";
import { clockIn, dateIn, dayAndMonth, ownZone } from "@/lib/times";
import { heading, hint, quiet } from "@/lib/ui";
import { boxed } from "./columns";
import { InOnePiece } from "./in-one-piece";
import { useMe, useWords } from "./screens";

type Missed = {
  /** To give to one's people. Nobody ever picks it up. */
  number: string | null;
  calls: { id: string; person_id: number; name: string; at: string }[];
};

const PATH = "/api/missed-calls";
const call =
  "flex min-h-12 items-center justify-center rounded-full border-2 border-accent px-5 py-1 text-center text-lg font-semibold text-accent focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

/** Who let the user's number ring, a line each, until they are put away. A number can be faked, so the
 * line speaks of the number, never of the person. `turn` changes when Today was read again. */
export function MissedCalls({ turn }: { turn: unknown }) {
  const words = useWords();
  const t = words.phones.missed;
  const me = useMe();
  const { data, reload } = useLoad<Missed>(me?.takes_missed_calls ? PATH : null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => reload(), [turn, reload]);
  if (!data?.calls.length) return null;

  async function putAway(id: string) {
    setBusy(true);
    setFailed(false);
    try {
      await api(`${PATH}/${encodeURIComponent(id)}`, { method: "DELETE" });
      reload();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const zone = ownZone();
  const when = (at: Date) =>
    `${dateIn(zone, at) === dateIn(zone) ? "" : `${dayAndMonth(at, words)}, `}${clockIn(zone, at, words)}`;
  return (
    <section className={`flex flex-col gap-4 rounded-2xl border-2 border-accent px-5 py-4 ${boxed}`}>
      {data.calls.map(({ id, person_id, name, at }) => (
        <div key={id} className="flex flex-col gap-2">
          <p className="text-xl wrap-anywhere">
            <span className="font-semibold">{t.rang(name)}</span>
            <span className={hint}> · {when(new Date(at))}</span>
          </p>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <Link
              href={`/${me?.calls_phones ? "phone" : "ring"}?person=${person_id}`}
              aria-label={words.ring.call(name)}
              className={call}
            >
              {words.account.callBack}
            </Link>
            <button type="button" disabled={busy} className={quiet} onClick={() => putAway(id)}>
              {t.away}
            </button>
          </div>
        </div>
      ))}
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
    </section>
  );
}

/** In Settings: the number, and how it is meant. */
export function MissedNumber() {
  const words = useWords();
  const t = words.phones.missed;
  const { data } = useLoad<Missed>(PATH);
  if (!data?.number) return null;
  return (
    <section className="flex flex-col gap-2">
      <h2 className={heading}>{t.title}</h2>
      <p className="text-xl font-semibold">
        <InOnePiece text={words.aiLine.number(data.number)} number={data.number} />
      </p>
      <p className={hint}>{t.about}</p>
    </section>
  );
}
