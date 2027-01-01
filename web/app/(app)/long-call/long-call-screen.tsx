"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import app from "../../../../app.config.json";
import { Back } from "@/components/back";
import { Column, Columns, middle, sheet } from "@/components/columns";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { Marked } from "@/components/marked";
import { useMe, useWords } from "@/components/screens";
import { ApiError, api } from "@/lib/api";
import { minutesNow, PATH, type Told } from "@/lib/long-calls";
import { card, primary, secondary, title } from "@/lib/ui";

const POLL_MS = 10_000;

const watchHash = (changed: () => void) => {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
};

/** What the alert opens: someone chose the user to be told of their long calls. The ID is after the #. */
export function LongCallScreen() {
  const id = useSyncExternalStore(watchHash, () => window.location.hash.slice(1), () => null);
  return id === null ? <Loading /> : <Alert key={id} id={id} />;
}

function Alert({ id }: { id: string }) {
  const words = useWords();
  const t = words.longCalls;
  const deactivated = useMe()?.deactivated; // then there is no menu, and nobody can be rung
  const [seen, setSeen] = useState<{ told: Told; at: number; now: number } | null>(null);
  const [failed, setFailed] = useState<ApiError | true | null>(null);
  const [turn, setTurn] = useState(0);
  const path = `${PATH}/told/${encodeURIComponent(id)}`;
  // Not this user's, a day old, switched off, or no longer connected. Which one isn't said.
  const gone = failed instanceof ApiError && failed.status < 500 && failed.status !== 401;

  useEffect(() => {
    if (gone) return;
    let active = true;
    const look = () =>
      api<Told>(path).then(
        (told) => {
          if (!active) return;
          setSeen({ told, at: Date.now(), now: Date.now() });
          setFailed(null);
        },
        (error) => {
          if (!active) return;
          setFailed(error instanceof ApiError ? error : true);
          // What is known goes on counting.
          setSeen((before) => before && { ...before, now: Date.now() });
        },
      );
    void look();
    const timer = setInterval(look, POLL_MS);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [path, turn, gone]);

  if (gone) {
    return (
      <div className="flex flex-1 flex-col justify-center gap-8 wide:justify-start">
        <h1 className={title}>{t.gone}</h1>
        <Link href="/" className={secondary}>
          {words.ring.backToToday}
        </Link>
      </div>
    );
  }
  if (!seen) {
    if (!failed) return <Loading />;
    return <LoadFailed error={failed} onRetry={() => setTurn((now) => now + 1)} />;
  }

  const { told } = seen;
  const { name, state } = told;
  const over = state === "over" || state === "fine";
  const heading = state === "fine" ? t.isFine(name) : state === "over" ? t.over(name) : t.onOne(name);

  return (
    <div className={middle}>
      <Columns>
        <Column>
          <div className={`flex flex-col gap-4 ${sheet}`}>
            <h1 aria-live="polite" className={`${title} wrap-anywhere`}>
              {heading}
            </h1>
            <p className="text-4xl font-semibold tabular-nums text-accent">
              {t.lasted(minutesNow(told, seen.at, seen.now))}
            </p>
            {!over && <p className="text-xl">{state === "unknown" ? t.unknown : t.known}</p>}
          </div>
        </Column>
        <Column>
          {deactivated ? (
            <Back to="/">{app.name}</Back>
          ) : (
            <Link href={`/talk?person=${told.person_id}`} className={over ? secondary : primary}>
              {words.today.call(name)}
            </Link>
          )}
          {!over && (
            <div className={`${card} flex flex-col gap-3`}>
              <p className="text-xl font-semibold">{t.say}</p>
              <p className="text-lg">
                <Marked text={t.numbers}>
                  {(number) => (
                    <a href={`tel:${number}`} className="font-semibold underline underline-offset-4">
                      {number}
                    </a>
                  )}
                </Marked>
              </p>
            </div>
          )}
        </Column>
      </Columns>
    </div>
  );
}
