"use client";

import { type FormEvent, useState } from "react";
import { ApiError, api } from "@/lib/api";
import type { Person } from "@/lib/people";
import { field, hint, label, quiet, secondary } from "@/lib/ui";
import { useMe, useWords } from "./screens";

type Props = { person: Person; onDone: () => void; onCancel?: () => void };

/** Why a number couldn't be saved, in the user's words. */
export function useNumber(person: Person, onDone: () => void) {
  const words = useWords();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function save(phone: string) {
    setBusy(true);
    setProblem(null);
    try {
      await api(`/api/people/${person.id}`, { method: "PATCH", json: { phone } });
      onDone();
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      const taken = error instanceof ApiError && error.detail === "phone_taken";
      setProblem(taken ? words.line.taken : status === 422 ? words.line.wrong : words.didntSave);
    } finally {
      setBusy(false);
    }
  }

  return { busy, problem, save };
}

/** Typed once. Only where the AI may ring it is the number itself kept, and the hint says which. */
export function NumberForm({ person, onDone, onCancel }: Props) {
  const words = useWords();
  const me = useMe();
  const keeps = (me?.rings_phones || me?.calls_phones) === true && !person.stopped; // as the server does
  const { busy, problem, save } = useNumber(person, onDone);

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void save(String(new FormData(event.currentTarget).get("phone")));
  }

  return (
    <form onSubmit={send} className="flex flex-col gap-4">
      <label className="flex flex-col gap-2">
        <span className={label}>{words.line.number}</span>
        <input name="phone" type="tel" required maxLength={24} autoComplete="off" className={field} />
        <span className={hint}>{keeps ? words.aiLine.ringKept : words.line.kept}</span>
      </label>
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      <button type="submit" disabled={busy} className={secondary}>
        {words.save}
      </button>
      {onCancel && (
        <button type="button" className={quiet} onClick={onCancel}>
          {words.cancel}
        </button>
      )}
    </form>
  );
}
