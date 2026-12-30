"use client";

import { type FormEvent, useRef, useState } from "react";
import { ApiError, api, limitReached } from "@/lib/api";
import { htmlLang } from "@/lib/languages";
import type { Person, SpeaksAs } from "@/lib/people";
import { BEFORE, type Before, type Comes, LONGEST, type PersonTimes, type Timed, whyNotSet, type Written } from "@/lib/timed-calls";
import { ownZone } from "@/lib/times";
import { asksWhoSpeaks, saveAndDraft } from "@/lib/who-speaks";
import { chip, field, hint, label, primary, quiet, secondary } from "@/lib/ui";
import { AskFirst } from "./ask-first";
import { above, wideForm } from "./columns";
import { OwnNumber } from "./own-number";
import { useWords } from "./screens";
import { WhoSpeaks } from "./who-speaks";
import { WhenFields, type When } from "./when-fields";

type Props = {
  person: Person;
  times: PersonTimes;
  /** The one to change. */
  old?: Timed;
  when: When;
  /** It has the page to itself. */
  page?: boolean;
  onDone: (day: string) => void;
  onCancel: () => void;
};

/**
 * A call that the AI makes by itself. What it says is the usual question, or the user's own words: they
 * are checked, and the user reads exactly what will be said before anything is set.
 */
export function TimedCallForm({ person, times, old, when: first, page, onDone, onCancel }: Props) {
  const words = useWords();
  const t = words.timed;
  const [when, setWhen] = useState(first);
  const [before, setBefore] = useState<Before | null>(old ? old.tell_before : 5);
  const [text, setText] = useState(old?.wrote ?? "");
  // Approved once, the same words need no second look.
  const [ready, setReady] = useState<(Omit<Written, "approval"> & { approval?: string }) | null>(
    old?.wrote && old.says ? { says: old.says, back: null } : null,
  );
  // Which of the two was waiting while we ask whether a man or a woman speaks.
  const [asking, setAsking] = useState<"better" | "own" | null>(null);
  const [tried, setTried] = useState(false);
  const b = words.bringIn;
  const { brings } = times;
  const [comes, setComes] = useState<Comes | null>(old?.comes ?? null);
  // Both can be put right here, and then the form goes on as it was.
  const [has, setHas] = useState({ yes: brings?.agreed === true, number: Boolean(brings?.own_ending) });
  const misses = !comes ? null : !has.yes ? "yes" : comes === "phone" && !has.number ? "number" : null;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [dayField, timeField] = [useRef<HTMLInputElement>(null), useRef<HTMLInputElement>(null)];
  const path = `/api/people/${person.id}/timed-calls`;
  const typed = text.trim();
  const lang = htmlLang(person.language);

  const why = (error: unknown) =>
    limitReached(error, words) ??
    (error instanceof ApiError ? (whyNotSet(error.detail, words) ?? (error.detail === "Not a phone number" ? words.line.wrong : null)) : null) ??
    words.didntSave;

  async function doing(work: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await work();
    } catch (error) {
      if (error instanceof ApiError && error.detail === "approve_again") setReady(null);
      // Taken back or removed since this page was opened.
      if (error instanceof ApiError && error.detail === "not_told") setHas((now) => ({ ...now, yes: false }));
      if (error instanceof ApiError && error.detail === "no_own_number") setHas((now) => ({ ...now, number: false }));
      setProblem(why(error));
    } finally {
      setBusy(false);
    }
  }

  const written = (better: boolean) =>
    api<Written>(`${path}/write`, { method: "POST", json: { text: typed, better } });

  /** Null: first we have to know who speaks. */
  async function check(better: boolean) {
    setReady(null);
    setAsking(null);
    try {
      return await written(better);
    } catch (error) {
      if (!asksWhoSpeaks(error)) throw error;
      setAsking(better ? "better" : "own");
      return null;
    }
  }

  const improve = () => doing(async () => setReady(await check(true)));

  /** In Hindi and some others a verb shows it. Asked once, and kept as in My voice. */
  const speakAs = (speaks_as: NonNullable<SpeaksAs>) =>
    doing(async () => {
      const save = () => api("/api/me", { method: "PATCH", json: { speaks_as } });
      const after = await saveAndDraft(save, () => written(asking === "better"));
      if ("unsaved" in after) throw after.unsaved;
      setAsking(null);
      if ("refused" in after) throw after.refused;
      setReady(after.draft);
    });

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTried(true);
    if (!when.day) return dayField.current?.focus();
    if (!when.time) return timeField.current?.focus();
    if (asking || misses) return;
    void doing(async () => {
      let approved = ready;
      if (typed && !comes && !approved) {
        // Every word is checked. Only if they hear something else than was typed is it shown first.
        approved = await check(false);
        if (!approved || approved.says !== typed) return setReady(approved);
      }
      await api(old ? `/api/timed-calls/${old.id}` : path, {
        method: old ? "PUT" : "POST",
        json: {
          date: when.day,
          time: when.time,
          timezone: ownZone(),
          repeat: when.repeat,
          tell_before: before,
          ...(comes ? { comes } : {}),
          ...(typed && !comes && approved
            ? { wrote: typed, says: approved.says, approval: approved.approval ?? "" }
            : {}),
        },
      });
      onDone(when.day);
    });
  }

  function choose(how: Comes | null) {
    setComes(how);
    setProblem(null);
    if (how && before === null) setBefore(5); // or nobody would keep a phone near
  }

  const look = `flex flex-col gap-6 ${page ? wideForm : ""}`;
  const choice = brings && (
    <>
      <Choice
        title={b.what}
        name="what"
        chosen={comes !== null}
        of={[
          [false, b.aiTalks],
          [true, b.bringMe],
        ]}
        onChoose={(bring) => choose(bring ? (comes ?? brings.ways[0]) : null)}
      />
      {comes && brings.ways.length > 1 && (
        <Choice
          title={b.howIn}
          name="how"
          chosen={comes}
          of={brings.ways.map((way): [Comes, string] => [way, way === "phone" ? b.myPhone : b.thePage])}
          onChoose={choose}
        />
      )}
    </>
  );
  const cancel = (
    <button type="button" disabled={busy} onClick={onCancel} className={quiet}>
      {words.cancel}
    </button>
  );

  // Not inside the form, because each of these has one of its own.
  if (misses) {
    return (
      <div className={look}>
        {choice}
        <div className={`flex flex-col gap-4 ${above}`}>
          <p className={hint}>{b.about}</p>
          {misses === "yes" ? (
            <>
              <p className="text-xl">{words.aiLine.not_told}</p>
              <AskFirst person={person} forPhone onDone={() => setHas((now) => ({ ...now, yes: true }))} />
            </>
          ) : (
            <>
              <p className="text-xl">{words.phones.why.no_own_number}</p>
              <OwnNumber onSaved={() => setHas((now) => ({ ...now, number: true }))} />
            </>
          )}
          {cancel}
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={save} className={look}>
      {choice}
      <p className={`${hint} ${above}`}>{comes ? b.about : t.about}</p>
      <WhenFields
        when={when}
        onChange={setWhen}
        missing={tried}
        needsTime
        dayField={dayField}
        timeField={timeField}
      />
      {comes && brings && (
        <div className={`flex flex-col gap-3 ${above}`}>
          <p className={hint}>{t.hears}</p>
          <p lang={lang} className="text-xl">
            {times.begins} {brings.asks}
          </p>
        </div>
      )}
      {!comes && (
      <div className={`flex flex-col gap-3 ${above}`}>
        <label className="flex flex-col gap-2">
          <span className={label}>{t.says}</span>
          <textarea
            className={`${field} py-3`}
            rows={2}
            maxLength={LONGEST}
            value={text}
            onChange={(event) => {
              setText(event.target.value);
              setReady(null); // what was approved were other words
              setAsking(null);
            }}
          />
        </label>
        {!typed && <p className={hint}>{t.usual(times.usual)}</p>}
        {typed && asking && <WhoSpeaks busy={busy} onChoose={(who) => void speakAs(who)} />}
        {typed && !ready && !asking && (
          <button type="button" disabled={busy} className={secondary} onClick={improve}>
            {t.better}
          </button>
        )}
        {typed && ready && (
          <div role="status" className="flex flex-col gap-3 rounded-2xl border-2 border-accent p-4">
            <p className={hint}>{t.first}</p>
            <p lang={lang} className="text-lg">
              {times.begins}
            </p>
            <p className={hint}>{t.hears}</p>
            <p lang={lang} className="text-xl font-semibold">
              {ready.says}
            </p>
            {ready.back && <p className="text-lg text-muted">{ready.back}</p>}
            {ready.approval && <p className={hint}>{t.check}</p>}
          </div>
        )}
      </div>
      )}
      <fieldset className={above}>
        <legend className={`${label} mb-3`}>{t.tellMe}</legend>
        <div className="flex flex-wrap gap-2">
          {(comes ? BEFORE : [...BEFORE, null]).map((minutes) => (
            <label key={minutes ?? "none"} className={chip}>
              <input
                type="radio"
                name="before"
                className="sr-only"
                checked={minutes === before}
                onChange={() => setBefore(minutes)}
              />
              {minutes === null ? t.noTell : t.minutes(minutes)}
            </label>
          ))}
        </div>
      </fieldset>
      <div className={`flex flex-col gap-3 ${above}`}>
        {problem && (
          <p role="alert" className="text-xl text-danger">
            {problem}
          </p>
        )}
        <button type="submit" disabled={busy} className={primary}>
          {words.save}
        </button>
        {cancel}
      </div>
    </form>
  );
}

type ChoiceOf<T> = { title: string; name: string; chosen: T; of: [T, string][]; onChoose: (one: T) => void };

function Choice<T>({ title, name, chosen, of, onChoose }: ChoiceOf<T>) {
  return (
    <fieldset className={above}>
      <legend className={`${label} mb-3`}>{title}</legend>
      <div className="flex flex-wrap gap-2">
        {of.map(([value, text]) => (
          <label key={text} className={chip}>
            <input
              type="radio"
              name={name}
              className="sr-only"
              checked={value === chosen}
              onChange={() => onChoose(value)}
            />
            {text}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
