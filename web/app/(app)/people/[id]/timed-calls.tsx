"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Confirm } from "@/components/confirm";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useMe, useWords } from "@/components/screens";
import { TimedCallForm } from "@/components/timed-call-form";
import { NewTimedCall } from "@/components/timed-call-new";
import { type Chat, Lines } from "@/components/what-was-said";
import { ApiError, api, limitReached, useLoad } from "@/lib/api";
import type { Person } from "@/lib/people";
import { momentText, type PersonTimes, type Timed, whyNone, whyNotSet } from "@/lib/timed-calls";
import { dayAndMonth } from "@/lib/times";
import { heading, hint, quiet, secondary } from "@/lib/ui";

const FRESH = { day: "", time: "", repeat: null };

/** The calls that the AI makes by itself, and what came of them. Hidden until the server allows it. */
export function TimedCalls({ person }: { person: Person }) {
  const words = useWords();
  const t = words.timed;
  const me = useMe();
  const path = `/api/people/${person.id}/timed-calls`;
  const { data: times, reload } = useLoad<PersonTimes>(me && !person.is_practice ? path : null);
  const [form, setForm] = useState<Timed | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const router = useRouter();
  if (!times || (!times.on && !times.noticed && !times.words.length)) return null;

  async function send(work: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await work();
    } catch (error) {
      const detail = error instanceof ApiError ? error.detail : null;
      setProblem(limitReached(error, words) ?? whyNotSet(detail, words) ?? words.didntSave);
    } finally {
      setBusy(false);
      reload();
    }
  }

  const skip = (call: Timed) => api(`/api/timed-calls/${call.id}/skip`, { method: "POST" });

  function done() {
    setForm(null);
    reload();
  }

  const why = whyNone(times.cannot, words);
  const ahead = times.calls.some((call) => call.next_at);
  return (
    <Fold title={t.title} open={ahead || Boolean(times.noticed)}>
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      {times.calls.map((call) =>
        form !== "new" && form?.id === call.id ? (
          <TimedCallForm
            key={call.id}
            person={person}
            times={times}
            old={call}
            when={{ day: call.date, time: call.time, repeat: call.repeat }}
            onDone={done}
            onCancel={() => setForm(null)}
          />
        ) : (
          <section key={call.id} className="flex flex-col gap-2 rounded-2xl border-2 border-foreground/10 p-4">
            {call.next_at && (
              <h3 className="text-xl font-semibold">{t.next(momentText(call.next_at, words))}</h3>
            )}
            {call.repeat && call.next_at && (
              <p className={hint}>
                {call.repeat === "daily" ? words.times.everyDay : words.calendar.weekly}
              </p>
            )}
            {call.next_at && call.says && <p className="text-lg">{call.says}</p>}
            {call.result && (
              <p className={hint}>
                {call.result_at && `${dayAndMonth(new Date(call.result_at), words)} · `}
                {t.last(t[call.result])}
              </p>
            )}
            {call.next_at && (
              <>
                <button
                  type="button"
                  disabled={busy}
                  className={secondary}
                  onClick={() => send(async () => skip(call))}
                >
                  {t.skip}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className={secondary}
                  onClick={() =>
                    send(async () => {
                      await skip(call);
                      router.push(`/ring?person=${person.id}`);
                    })
                  }
                >
                  {t.myself}
                </button>
                {times.on && (
                  <button type="button" disabled={busy} className={quiet} onClick={() => setForm(call)}>
                    {words.calendar.change}
                  </button>
                )}
              </>
            )}
            <button
              type="button"
              disabled={busy}
              className={quiet}
              onClick={() => send(() => api(`/api/timed-calls/${call.id}`, { method: "DELETE" }))}
            >
              {t.remove}
            </button>
          </section>
        ),
      )}
      {form === "new" ? (
        <NewTimedCall person={person} when={FRESH} onDone={done} onCancel={() => setForm(null)} />
      ) : (
        times.on &&
        !form && (
          <>
            {!times.calls.length && <p className="text-xl">{t.about}</p>}
            {why && times.cannot !== "not_told" ? (
              <p className="text-xl">{why}</p>
            ) : (
              <button type="button" className={secondary} onClick={() => setForm("new")}>
                {t.set}
              </button>
            )}
          </>
        )
      )}
      {times.noticed && times.noticed.lines.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className={heading}>{t.noticed}</h3>
          <ul className="flex flex-col gap-2 text-xl">
            {times.noticed.lines.map((line) => (
              <li key={line} className="border-l-4 border-accent pl-4">
                {line}
              </li>
            ))}
          </ul>
          <p className={hint}>{t.noticedHint}</p>
        </section>
      )}
      {times.words.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className={heading}>{t.words}</h3>
          <p className={hint}>{t.wordsHint}</p>
          {times.words.map(({ call_id, made_at }) => (
            <Said key={call_id} id={call_id} day={dayAndMonth(new Date(made_at), words)} name={person.name} />
          ))}
          <Confirm
            ask={t.forget}
            warning={t.forgetWarning}
            confirm={t.forget}
            busy={busy}
            onConfirm={() => send(() => api(`${path}/words`, { method: "DELETE" }))}
          />
        </section>
      )}
    </Fold>
  );
}

/** One call, read only once it is opened. Sarvam gives us these words only in English. */
function Said({ id, day, name }: { id: string; day: string; name: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Fold title={day} onOpen={() => setOpen(true)}>
      {open && <Load id={id} name={name} />}
    </Fold>
  );
}

function Load({ id, name }: { id: string; name: string }) {
  const { data, failed, reload } = useLoad<Chat["lines"]>(`/api/timed-calls/words/${id}`);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return <Lines chat={{ language: "en", lines: data }} person={name} />;
}
