"use client";

import { useRef, useState } from "react";
import { above, wideForm } from "@/components/columns";
import { useMe, useWords } from "@/components/screens";
import { NewTimedCall } from "@/components/timed-call-new";
import { type When, WhenFields } from "@/components/when-fields";
import { api, limitReached } from "@/lib/api";
import type { Draft } from "@/lib/calendar";
import { goOnHere } from "@/lib/focus";
import type { Person } from "@/lib/people";
import { ownZone } from "@/lib/times";
import { chip, field, hint, label, primary, quiet, title } from "@/lib/ui";

/** A new one, or the one it was made from. */
export const saveReminder = ({ id, person_id, date, time, repeat, note }: Draft) =>
  api<void>(id === undefined ? "/api/reminders" : `/api/reminders/${id}`, {
    method: id === undefined ? "POST" : "PUT",
    json: {
      person_id,
      date,
      time: time || null,
      timezone: ownZone(),
      note: note?.trim() || null,
      repeat,
    },
  });

type Props = {
  draft: Draft;
  people: Person[];
  /** It has the page to itself, and isn't in the elephant's narrow box. */
  page?: boolean;
  onDone: (day?: string) => void;
  onCancel: () => void;
};

/** Everything is checked here by the user. Speech only fills it in. */
export function ReminderForm({ draft, people, page, onDone, onCancel }: Props) {
  const words = useWords();
  const me = useMe();
  const t = words.calendar;
  const [who, setWho] = useState(draft.person_id);
  const [when, setWhen] = useState<When>({
    day: draft.date ?? "",
    time: draft.time ?? "",
    repeat: draft.repeat,
  });
  const { day, time, repeat } = when;
  const [byAi, setByAi] = useState(false);
  const [note, setNote] = useState(draft.note ?? "");
  const [tried, setTried] = useState(false);
  // In his box Save lies over the end of the form, so what gets the keyboard has to stop above it.
  const reached = page ? field : `${field} scroll-mb-28`;
  const [whoField, dayField] = [useRef<HTMLSelectElement>(null), useRef<HTMLInputElement>(null)];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const saved = draft.id === undefined ? null : `/api/reminders/${draft.id}`;

  async function send(change: () => Promise<void>, savedOn?: string) {
    setBusy(true);
    setError(null);
    try {
      await change();
      onDone(savedOn);
    } catch (reason) {
      setError(limitReached(reason, words) ?? words.didntSave);
      setBusy(false);
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    setTried(true);
    // What is missing may be out of sight, and then Save would seem to do nothing.
    if (who === null) return whoField.current?.focus();
    if (!day) return dayField.current?.focus();
    void send(() => saveReminder({ id: draft.id, person_id: who, date: day, time, repeat, note }), day);
  }

  const missing = draft.said !== undefined || tried;
  // Only for a new one on its own page. Nothing said to the elephant or dictated sets a call by the AI.
  const person = people.find((one) => one.id === who);
  const mayAi = page && draft.id === undefined && me?.times_calls && person && !person.is_practice && !person.is_sample;
  const choice = mayAi && (
    <fieldset className={above}>
      <legend className={`${label} mb-3`}>{words.timed.whoCalls}</legend>
      <div className="flex flex-wrap gap-2">
        {[false, true].map((ai) => (
          <label key={String(ai)} className={chip}>
            <input
              type="radio"
              name="caller"
              className="sr-only"
              checked={ai === byAi}
              onChange={() => setByAi(ai)}
            />
            {ai ? words.timed.ai : words.timed.i}
          </label>
        ))}
      </div>
    </fieldset>
  );
  if (mayAi && byAi) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className={title}>{words.ring.call(person.name)}</h1>
        {choice}
        <NewTimedCall page person={person} when={when} onDone={onDone} onCancel={onCancel} />
      </div>
    );
  }
  return (
    <form onSubmit={save} noValidate className={`flex flex-col gap-6 ${page ? wideForm : ""}`}>
      {/* The page may have been scrolled down when it opened. */}
      <h1
        ref={page ? goOnHere : undefined}
        tabIndex={-1}
        className={`${title} ${above} scroll-mt-14 outline-none`}
      >
        {t.remind}
      </h1>
      {draft.said !== undefined && (
        <div className={`flex flex-col gap-2 ${above}`}>
          <p className="border-l-4 border-accent pl-4 text-xl">{t.said(draft.said)}</p>
          <p className={hint}>{t.check}</p>
        </div>
      )}
      <label className="flex flex-col gap-2">
        <span className={label}>{t.who}</span>
        <select
          ref={whoField}
          className={reached}
          value={who ?? ""}
          onChange={(event) => setWho(event.target.value ? Number(event.target.value) : null)}
        >
          <option value="" />
          {people.map((person) => (
            <option key={person.id} value={person.id}>
              {person.name}
            </option>
          ))}
        </select>
        {missing && who === null && <span className="text-lg text-danger">{t.chooseWho}</span>}
      </label>
      {choice}
      <WhenFields
        when={when}
        onChange={setWhen}
        missing={missing}
        dayField={dayField}
        dayClass={reached}
      />
      <label className={`flex flex-col gap-2 ${above}`}>
        <span className={label}>{t.note}</span>
        <textarea
          className={`${field} py-3`}
          rows={2}
          maxLength={200}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>
      {/* In his box, which is low, the button to save stays in sight, and so does what went wrong. */}
      <div className={page ? `flex flex-col gap-3 ${above}` : "contents"}>
        <div
          className={`flex flex-col gap-3 ${page ? "" : "sticky bottom-0 shrink-0 bg-background"}`}
        >
          {error && (
            <p role="alert" className="text-xl text-danger">
              {error}
            </p>
          )}
          <button type="submit" disabled={busy} className={primary}>
            {words.save}
          </button>
        </div>
        <p className={hint}>{t.never}</p>
        {saved && (
          <a href={`${saved}/file`} className={`${quiet} flex items-center justify-center`}>
            {t.toPhone}
          </a>
        )}
        <button type="button" onClick={onCancel} disabled={busy} className={quiet}>
          {words.cancel}
        </button>
        {saved && (
          <button
            type="button"
            disabled={busy}
            onClick={() => send(() => api(saved, { method: "DELETE" }))}
            className={`${quiet} text-danger`}
          >
            {t.remove}
          </button>
        )}
      </div>
    </form>
  );
}
