"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { AskFirst } from "@/components/ask-first";
import { Confirm } from "@/components/confirm";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useMe, useWords } from "@/components/screens";
import { TimedCallForm } from "@/components/timed-call-form";
import { NewTimedCall } from "@/components/timed-call-new";
import { type Chat, Lines } from "@/components/what-was-said";
import { ApiError, api, limitReached, useLoad } from "@/lib/api";
import type { Person, Refusal } from "@/lib/people";
import { callPage } from "@/lib/phones";
import { momentText, type PersonTimes, type Timed, whyNone, whyNotSet } from "@/lib/timed-calls";
import { dayAndMonth } from "@/lib/times";
import { chip, heading, hint, quiet, secondary } from "@/lib/ui";
import { RingNow } from "./ring-now";
import { TheirNumber } from "./their-number";

const FRESH = { day: "", time: "", repeat: null };

type OnlyHere = "adults_only" | "other_language" | "no_number" | "not_told" | "not_checked";
type State = "ringing" | "connected" | "no_answer" | "busy" | "failed" | "unknown";
type Ring = { on: boolean; cannot: Refusal | OnlyHere | null; state: State | null; number?: boolean };

/** Reasons that a number or a yes here doesn't change. */
const cannotFor = (reason: string | null) =>
  reason !== null && !["no_number", "not_told", "not_checked"].includes(reason);

const ONLY_HERE: string[] = ["adults_only", "other_language", "no_number", "not_told", "not_checked"];

/**
 * Everything between their ordinary phone and the AI, with one number for all of it: it answers when
 * they ring the user, and it rings them, now or at a set time. Each part shows only where the server
 * allows it.
 */
export function AiCalls({ person, onChange }: { person: Person; onChange: () => void }) {
  const words = useWords();
  const t = words.timed;
  const line = words.aiLine;
  const me = useMe();
  const path = `/api/people/${person.id}/timed-calls`;
  const now = useLoad<Ring>(me?.rings_phones ? `/api/people/${person.id}/phone-ring` : null);
  const later = useLoad<PersonTimes>(me && !person.is_practice ? path : null);
  const [form, setForm] = useState<Timed | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const router = useRouter();

  function reload() {
    now.reload();
    later.reload();
  }

  if (me?.rings_phones && !now.data && !now.failed) return null; // both at once, or the page jumps
  const times = later.data;
  // Someone who hasn't said yes sees why nothing can be pressed here. The other reasons are on this
  // page already.
  const noYet = now.data?.cannot === "no_consent" && !person.is_practice;
  const { on, cannot, state } = now.data ?? { on: false, cannot: null, state: null };
  const ring = on && (!cannot || noYet || ONLY_HERE.includes(cannot) || state) ? now.data : null;
  const setsTimes = times?.on === true;
  // The shared number may be switched off. What was saved for it stays theirs to change and remove.
  const answers = me?.has_line === true && !me.paused?.includes("shared_line");
  const has = person.phone_ending;
  const rings = ring !== null || setsTimes;
  if (!rings && !answers && !(me?.has_line && has) && !times?.noticed && !times?.words.length) return null;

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

  const calls = times?.calls ?? [];
  const reason = ring ? cannot : (times?.cannot ?? null);
  // A call that nobody could check comes before how it seemed to go. A yes can wait until tomorrow, if
  // today's try is gone.
  const unchecked = reason === "not_checked";
  const asks = unchecked || (reason === "not_told" && !state);
  // Where the AI may never ring them, the number only tells it who rings the user.
  const mayRing = rings && (!cannotFor(reason) || Boolean(state));
  const noNumber = mayRing && !(ring ?? times)?.number;
  const said = state ?? reason;
  const canNow = ring !== null && !said;
  // Nobody can be rung at any time then, so the reason stands alone.
  const never = asks || noNumber || (setsTimes && cannotFor(times.cannot));
  const canLater = setsTimes && !never;
  const open = unchecked || Boolean(state) || calls.some((call) => call.next_at) || Boolean(times?.noticed);

  function setup() {
    if (form && form !== "new") return null; // one of those above is being changed
    if (noNumber && !unchecked) return state && <p className="text-xl">{line[state]}</p>;
    if (asks) {
      return (
        <>
          <p className="text-xl">{unchecked ? line.not_checked : line.not_told}</p>
          {/* Whoever was rung knew of it, so after such a call the question is only whether it may go on. */}
          <AskFirst person={person} forPhone again={unchecked} onDone={reload} />
        </>
      );
    }
    const why = state ? line[state] : whyNone(reason ?? (setsTimes ? times.cannot : null), words);
    return (
      <>
        {why && !canNow && (
          <p role="status" className="text-xl">
            {why}
          </p>
        )}
        {canNow && canLater && (
          <fieldset>
            <div className="flex flex-wrap gap-2">
              {(["now", "later"] as const).map((when) => (
                <label key={when} className={chip}>
                  <input
                    type="radio"
                    name={`when-${person.id}`}
                    className="sr-only"
                    checked={(when === "later") === (form === "new")}
                    onChange={() => setForm(when === "later" ? "new" : null)}
                  />
                  {line[when]}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {canNow && form !== "new" && <RingNow person={person} onDone={reload} />}
        {canLater && form === "new" && (
          <NewTimedCall person={person} when={FRESH} onDone={done} onCancel={() => setForm(null)} />
        )}
        {canLater && !canNow && form !== "new" && (
          <button type="button" className={secondary} onClick={() => setForm("new")}>
            {t.set}
          </button>
        )}
      </>
    );
  }

  return (
    <Fold title={line.calls} open={open}>
      {noNumber && has && <p className="text-xl">{line.no_number}</p>}
      {(mayRing || answers || has) && (
        <TheirNumber
          person={person}
          again={noNumber}
          onDone={() => {
            reload();
            onChange();
          }}
        />
      )}
      {rings && !(noNumber && !unchecked && !state) && <h3 className={heading}>{line.ringTitle}</h3>}
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      {calls.map((call) =>
        times && form !== "new" && form?.id === call.id ? (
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
            {call.next_at && call.comes && <p className={hint}>{words.bringIn.joins}</p>}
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
                      router.push(callPage(person, me));
                    })
                  }
                >
                  {t.myself}
                </button>
                {setsTimes && (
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
      {setup()}
      {answers && (
        <section className="flex flex-col gap-2">
          <h3 className={heading}>{words.line.title}</h3>
          <p className="text-xl">
            {words.line.about} {person.is_adult && words.line.chats}
          </p>
        </section>
      )}
      {times?.noticed && times.noticed.lines.length > 0 && (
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
      {times && times.words.length > 0 && (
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
