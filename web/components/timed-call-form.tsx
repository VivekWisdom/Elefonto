"use client";

import { type FormEvent, useRef, useState } from "react";
import { ApiError, api, limitReached } from "@/lib/api";
import { htmlLang } from "@/lib/languages";
import type { Person, SpeaksAs } from "@/lib/people";
import { BEFORE, type Before, LONGEST, type PersonTimes, type Timed, whyNotSet, type Written } from "@/lib/timed-calls";
import { ownZone } from "@/lib/times";
import { asksWhoSpeaks, saveAndDraft } from "@/lib/who-speaks";
import { chip, field, hint, label, primary, quiet, secondary } from "@/lib/ui";
import { above, wideForm } from "./columns";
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
  const [asking, setAsking] = useState(false);
  const [tried, setTried] = useState(false);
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
      setProblem(why(error));
    } finally {
      setBusy(false);
    }
  }

  const written = (better: boolean) =>
    api<Written>(`${path}/write`, { method: "POST", json: { text: typed, better } });

  const write = (better: boolean) =>
    doing(async () => {
      setReady(null);
      setAsking(false);
      try {
        setReady(await written(better));
      } catch (error) {
        if (!asksWhoSpeaks(error)) throw error;
        setAsking(true);
      }
    });

  /** In Hindi and some others a verb shows it. Asked once, and kept as in My voice. */
  const speakAs = (speaks_as: NonNullable<SpeaksAs>) =>
    doing(async () => {
      const save = () => api("/api/me", { method: "PATCH", json: { speaks_as } });
      const after = await saveAndDraft(save, () => written(true));
      if ("unsaved" in after) throw after.unsaved;
      setAsking(false);
      if ("refused" in after) throw after.refused;
      setReady(after.draft);
    });

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const phone = String(new FormData(event.currentTarget).get("phone") ?? "").trim();
    setTried(true);
    if (!when.day) return dayField.current?.focus();
    if (!when.time) return timeField.current?.focus();
    if (typed && !ready) return setProblem(t.approve);
    void doing(async () => {
      await api(old ? `/api/timed-calls/${old.id}` : path, {
        method: old ? "PUT" : "POST",
        json: {
          phone: phone || null,
          date: when.day,
          time: when.time,
          timezone: ownZone(),
          repeat: when.repeat,
          tell_before: before,
          ...(typed && ready
            ? { wrote: typed, says: ready.says, approval: ready.approval ?? "" }
            : {}),
        },
      });
      onDone(when.day);
    });
  }

  return (
    <form onSubmit={save} className={`flex flex-col gap-6 ${page ? wideForm : ""}`}>
      <p className={`${hint} ${above}`}>{t.about}</p>
      <WhenFields
        when={when}
        onChange={setWhen}
        missing={tried}
        needsTime
        dayField={dayField}
        timeField={timeField}
      />
      {!old && (
        <label className="flex flex-col gap-2">
          <span className={label}>{words.aiLine.ringNumber}</span>
          <input name="phone" type="tel" required maxLength={24} autoComplete="off" className={field} />
          <span className={hint}>{t.numberKept}</span>
        </label>
      )}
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
              setAsking(false);
            }}
          />
        </label>
        {!typed && <p className={hint}>{t.usual(times.usual)}</p>}
        {typed && asking && <WhoSpeaks busy={busy} onChoose={(who) => void speakAs(who)} />}
        {typed && !ready && !asking && (
          <div className="flex flex-col gap-3 wide:flex-row">
            <button type="button" disabled={busy} className={secondary} onClick={() => write(true)}>
              {t.better}
            </button>
            <button type="button" disabled={busy} className={secondary} onClick={() => write(false)}>
              {t.own}
            </button>
          </div>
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
      <fieldset className={above}>
        <legend className={`${label} mb-3`}>{t.tellMe}</legend>
        <div className="flex flex-wrap gap-2">
          {[...BEFORE, null].map((minutes) => (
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
        <button type="button" disabled={busy} onClick={onCancel} className={quiet}>
          {words.cancel}
        </button>
      </div>
    </form>
  );
}
