"use client";

import { useEffect, useState } from "react";
import { api, limitReached } from "@/lib/api";
import type { OwnQuestion } from "@/lib/questions";
import { card, field, hint, label, quiet, secondary } from "@/lib/ui";
import { MayBringUp } from "./may-bring-up";
import { useWords } from "./screens";

const LONGEST = 400; // as in core/month.py
const LONGEST_GUESS = 120;

const big = "text-2xl font-semibold text-balance";

/** One that was made from the user's recaps, if there is one ready. Any failure means there is none:
 * then the page shows a fixed one. `justLook` never starts making one: a page about many people
 * would use up the day's few. */
export function useOwnQuestion(personId: number | null, justLook = false) {
  const [found, setFound] = useState<{ personId: number; own: OwnQuestion | null } | null>(null);
  useEffect(() => {
    if (personId === null) return;
    let active = true;
    api<OwnQuestion | null>(`/api/people/${personId}/ask${justLook ? "?just_look=true" : ""}`).then(
      (own) => active && setFound({ personId, own }),
      () => null,
    );
    return () => {
      active = false;
    };
  }, [personId, justLook]);
  return found && found.personId === personId ? found.own : null;
}

type AskProps = {
  question: string;
  /** A model wrote it, so the page says so. */
  byAi: boolean;
  guess: string;
  onGuess: (guess: string) => void;
  onAnother: () => void;
  onSkip: () => void;
};

/** Before a call. The guess stays on this page: it is never sent or saved. */
export function AskThem({ question, byAi, guess, onGuess, onAnother, onSkip }: AskProps) {
  const t = useWords().question;
  return (
    <section className={`${card} flex flex-col gap-3`}>
      <div className="flex flex-col gap-1">
        <p className={big}>{question}</p>
        {byAi && <p className={hint}>{t.byAi}</p>}
      </div>
      <label className="flex flex-col gap-2">
        <span className={label}>{t.guess}</span>
        <input
          className={field}
          value={guess}
          maxLength={LONGEST_GUESS}
          autoComplete="off"
          onChange={(event) => onGuess(event.target.value)}
        />
      </label>
      {/* The line about the AI says so already. */}
      {!byAi && <p className={hint}>{t.onlyYou}</p>}
      <button type="button" onClick={onAnother} className={quiet}>
        {t.another}
      </button>
      <button type="button" onClick={onSkip} className={quiet}>
        {t.skip}
      </button>
    </section>
  );
}

type AnswerProps = {
  person: { id: number; is_practice: boolean; is_adult: boolean };
  question: string;
  guess: string;
  onSkip: () => void;
};

/** After the two talked. Only what they press Keep on is saved, as one more thing to remember. */
export function TheirAnswer({ person, question, guess, onSkip }: AnswerProps) {
  const words = useWords();
  const t = words.question;
  const [right, setRight] = useState<boolean | null>(null);
  const [answer, setAnswer] = useState("");
  const [forAi, setForAi] = useState(true);
  const [busy, setBusy] = useState(false);
  const [kept, setKept] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const guessed = guess.trim();

  if (kept) {
    return (
      <p role="status" className="text-xl">
        {words.moment.kept}
      </p>
    );
  }

  async function keep(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      // With the question, because an answer such as "Marbles!" says little by itself.
      const json = { text: `${question} ${answer.trim()}`, for_ai: person.is_adult && forAi };
      await api(`/api/people/${person.id}/moments`, { method: "POST", json });
      setKept(true);
    } catch (reason) {
      setError(limitReached(reason, words) ?? words.didntSave);
    } finally {
      setBusy(false);
    }
  }

  const choose = (yes: boolean) => {
    setRight(yes);
    setAnswer(yes ? guessed : "");
  };
  const choice = `${secondary} aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-white`;
  return (
    <form onSubmit={keep} className={`${card} flex flex-col gap-3`}>
      <h2 className={big}>{question}</h2>
      {guessed && (
        <>
          <p className="text-xl wrap-anywhere">{t.guessed(guessed)}</p>
          <button type="button" aria-pressed={right === true} onClick={() => choose(true)} className={choice}>
            {t.got}
          </button>
          <button type="button" aria-pressed={right === false} onClick={() => choose(false)} className={choice}>
            {t.surprised}
          </button>
        </>
      )}
      {(!guessed || right !== null) && (
        <>
          <label className="flex flex-col gap-2">
            <span className={label}>{t.said}</span>
            <textarea
              className={`${field} py-3`}
              rows={2}
              maxLength={LONGEST - question.length - 1}
              value={answer}
              onChange={(event) => setAnswer(event.target.value)}
            />
          </label>
          {/* The AI never chats with anyone under 18. */}
          {person.is_adult && <MayBringUp on={forAi} onChange={setForAi} />}
          {error && (
            <p role="alert" className="text-xl text-danger">
              {error}
            </p>
          )}
          <button type="submit" disabled={busy || !answer.trim()} className={secondary}>
            {person.is_practice ? words.save : t.keep}
          </button>
        </>
      )}
      <button type="button" onClick={onSkip} disabled={busy} className={quiet}>
        {t.skip}
      </button>
    </form>
  );
}
