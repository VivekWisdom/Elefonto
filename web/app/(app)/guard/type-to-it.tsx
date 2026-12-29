"use client";

import { useState } from "react";
import { CallLanguagePicker } from "@/components/call-language";
import { sheet } from "@/components/columns";
import { useWords } from "@/components/screens";
import { WhatHappened } from "@/components/stranger-calls";
import { api, limitReached } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import { newSigns, type Sign, type Typed } from "@/lib/guard";
import { ALL_LANGUAGES, htmlLang, isLanguage } from "@/lib/languages";
import { field, heading, hint, label, primary, quiet, secondary } from "@/lib/ui";

type Turn = { said: string | null; answer: Typed; fresh: Sign[] };

const LONGEST = 500;

/** A call that is typed, with the reason for each step. Nothing of it is saved. */
export function TypeToIt() {
  const words = useWords();
  const t = words.guard;
  const [language, setLanguage] = useState<CallLanguage>(
    isLanguage(words.language) ? words.language : "en",
  );
  const [turns, setTurns] = useState<Turn[]>([]);
  const [said, setSaid] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const last = turns.at(-1)?.answer;
  const over = last?.state === "ended";

  async function ask(what: { said?: string; nobody_came?: boolean }) {
    setBusy(true);
    setError(null);
    try {
      const found = [...turns];
      const send = async (json: object) => {
        const answer = await api<Typed>("/api/guard/try", { method: "POST", json });
        const before = found.at(-1)?.answer;
        found.push({
          said: "said" in json ? String(json.said) : null,
          answer,
          fresh: newSigns(before?.signs ?? [], answer.signs),
        });
        return answer.call;
      };
      const call = last?.call ?? (await send({ language }));
      await send({ language, call, ...what });
      setTurns(found);
      setSaid("");
    } catch (reason) {
      setError(limitReached(reason, words) ?? words.didntSave);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`flex flex-col gap-4 ${sheet}`}>
      <h2 className={heading}>{t.tryIt}</h2>
      <p className={hint}>{t.tryAbout}</p>
      <CallLanguagePicker
        title={t.language}
        value={language}
        offered={ALL_LANGUAGES}
        disabled={busy || turns.length > 0}
        onChange={setLanguage}
      />
      {turns.length > 0 && (
        <ol className="flex flex-col gap-4" aria-live="polite">
          {turns.map(({ said: they, answer, fresh }, at) => (
            <li key={at} className="flex flex-col gap-2">
              {they && (
                <p
                  lang={htmlLang(language)}
                  className="max-w-[88%] self-end rounded-3xl rounded-br-md bg-accent px-4 py-2 text-xl text-white wrap-anywhere"
                >
                  {they}
                </p>
              )}
              {answer.says.length > 0 && (
                <p
                  lang={htmlLang(language)}
                  className="max-w-[88%] self-start rounded-3xl rounded-bl-md border-2 border-foreground/10 bg-white px-4 py-2 text-xl"
                >
                  {answer.says.map(({ text }) => text).join(" ")}
                </p>
              )}
              {(answer.why || fresh.length > 0) && (
                <div className="border-l-4 border-foreground/20 pl-3 text-lg text-muted">
                  {answer.why && <p>{t.why[answer.why]}</p>}
                  {fresh.map((sign) => (
                    <p key={sign} className="font-semibold text-danger">
                      {t.sign[sign]}
                    </p>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}

      {last && over ? (
        <div role="status" className="flex flex-col gap-3 rounded-2xl border-2 border-foreground/20 px-4 py-3">
          <p className="text-xl font-semibold">
            {t.over}
            {last.outcome && ` · ${t.outcome[last.outcome]}`}
          </p>
          {last.outcome && <WhatHappened call={{ ...last, outcome: last.outcome }} />}
        </div>
      ) : (
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (said.trim()) void ask({ said: said.trim() });
          }}
        >
          {last?.state === "ringing" && (
            <div className="flex flex-col gap-3">
              <p role="status" className="text-xl font-semibold">
                {t.rang}
              </p>
              <button
                type="button"
                disabled={busy}
                className={secondary}
                onClick={() => void ask({ nobody_came: true })}
              >
                {t.nobodyPicksUp}
              </button>
            </div>
          )}
          <label className="flex flex-col gap-2">
            <span className={label}>{t.say}</span>
            <textarea
              required
              rows={3}
              maxLength={LONGEST}
              lang={htmlLang(language)}
              value={said}
              onChange={(event) => setSaid(event.target.value)}
              className={`${field} py-3`}
            />
          </label>
          <button type="submit" disabled={busy} className={primary}>
            {busy ? words.oneMoment : t.send}
          </button>
        </form>
      )}
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      {turns.length > 0 && (
        <button
          type="button"
          disabled={busy}
          className={over ? secondary : quiet}
          onClick={() => {
            setTurns([]);
            setSaid("");
            setError(null);
          }}
        >
          {t.again}
        </button>
      )}
    </section>
  );
}
