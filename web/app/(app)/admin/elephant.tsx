"use client";

import { type FormEvent, useState } from "react";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { Record as RecordIt } from "@/components/record";
import { api, useLoad } from "@/lib/api";
import { ALL_LANGUAGES, htmlLang, type Language, LANGUAGES, langOf } from "@/lib/languages";
import { type Card, hisAnswer, OUTCOMES, TASKS } from "@/lib/tell";
import { ownZone } from "@/lib/times";
import { field, hint, label, secondary } from "@/lib/ui";
import { en } from "@/lib/words/en";
import { AskFirst, Said } from "./ask-first";
import { small } from "./features";
import { dayOf, elephant as t } from "./texts";

const SECONDS = 20; // as on Today
const LONGEST = 500; // `LONGEST` in core/elephant.py

export const SENTENCES = ["understood", "who", "again", "cannot", "silent"] as const;
export const AFTER = ["pressed", "closed", "wrong"] as const;
type What = (typeof SENTENCES)[number] | (typeof AFTER)[number];
type Counted = Partial<Record<What, number>>;
type Counts = {
  since: string;
  all: Counted;
  days: { day: string; told: number; understood: number }[];
  languages: Record<string, Counted>;
  tasks: Record<string, Counted>;
};
type Sent = {
  id: string;
  day: string;
  said: string;
  language: Language;
  outcome: (typeof OUTCOMES)[number];
  task: (typeof TASKS)[number] | null;
};
/** `counts` is null before the database has the tables. */
type HowHeDoes = { counts: Counts | null; sentences: Sent[] };

/** How the elephant on Today understands: try a sentence, the counts, and what users chose to send. */
export function Elephant() {
  const { data, failed, reload } = useLoad<HowHeDoes>("/api/elephant");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return (
    <>
      {data.counts ? <HowOften counts={data.counts} /> : <p className="text-lg">{t.notReady}</p>}
      <div>
        <Fold title={t.sent(data.sentences.length)}>
          <Sentences all={data.sentences} onChange={reload} />
        </Fold>
        <Fold title={t.bench}>
          <Bench />
        </Fold>
      </div>
    </>
  );
}

// --- counts

const sum = (counted: Counted, of: readonly What[]) =>
  of.reduce((all, what) => all + (counted[what] ?? 0), 0);

function HowOften({ counts }: { counts: Counts }) {
  const told = sum(counts.all, SENTENCES);
  return (
    <>
      <p className={hint}>{t.about(dayOf(counts.since))}</p>
      {told === 0 && <p className="text-lg">{t.nothingYet}</p>}
      {told > 0 && (
        <>
          <p className="text-xl font-semibold">{t.sentences(told)}</p>
          <Rows rows={SENTENCES.map((what) => [t.what[what], counts.all[what] ?? 0])} />
          <h3 className={label}>{t.afterwards}</h3>
          <Rows rows={AFTER.map((what) => [t.what[what], counts.all[what] ?? 0])} />
          <div>
            <Fold title={t.byDay}>
              <Rows
                rows={counts.days.map(({ day, told, understood }) => [
                  dayOf(day),
                  t.ofThem(understood, told),
                ])}
              />
            </Fold>
            <Fold title={t.byLanguage}>
              <Each of={counts.languages} name={(key) => LANGUAGES[key as Language]?.english ?? t.few} />
            </Fold>
            <Fold title={t.byTask}>
              <Each of={counts.tasks} name={(key) => t.tasks[key as keyof typeof t.tasks] ?? t.few} />
            </Fold>
          </div>
        </>
      )}
    </>
  );
}

/** One language or task each, with what isn't 0. */
function Each({ of, name }: { of: Record<string, Counted>; name: (key: string) => string }) {
  const all = Object.entries(of).sort(
    ([a, one], [b, other]) =>
      Number(a === "other") - Number(b === "other") ||
      sum(other, SENTENCES) - sum(one, SENTENCES),
  );
  return (
    <>
      <p className={hint}>{t.fewHint}</p>
      <ul className="flex flex-col divide-y divide-foreground/10">
        {all.map(([key, counted]) => (
          <li key={key} className="py-2 text-lg">
            <p className="font-semibold">
              {name(key)}: {t.sentences(sum(counted, SENTENCES))}
            </p>
            <p className={hint}>
              {[...SENTENCES, ...AFTER]
                .filter((what) => counted[what])
                .map((what) => `${t.what[what]} ${counted[what]}`)
                .join(" · ")}
            </p>
          </li>
        ))}
      </ul>
    </>
  );
}

function Rows({ rows }: { rows: (readonly [string, string | number])[] }) {
  return (
    <dl className="flex flex-col">
      {rows.map(([name, value], at) => (
        <div
          key={at}
          className="flex items-baseline justify-between gap-4 border-t border-foreground/10 py-2 text-lg"
        >
          <dt className="min-w-0 wrap-anywhere">{name}</dt>
          <dd className="max-w-[60%] text-right font-semibold tabular-nums wrap-anywhere">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// --- sentences that somebody chose to send

function Sentences({ all, onChange }: { all: Sent[]; onChange: () => void }) {
  return (
    <>
      <p className={hint}>{t.sentAbout}</p>
      <ul className="flex flex-col divide-y divide-foreground/10">
        {all.map((one) => (
          <Sentence key={one.id} sent={one} onChange={onChange} />
        ))}
      </ul>
    </>
  );
}

function Sentence({ sent, onChange }: { sent: Sent; onChange: () => void }) {
  const { id, day, said, language, outcome, task } = sent;
  const [step, setStep] = useState<"no" | "ask" | "busy" | "failed">("no");

  async function remove() {
    setStep("busy");
    try {
      await api(`/api/elephant/sentences/${id}`, { method: "DELETE" });
      onChange();
    } catch {
      setStep("failed");
    }
  }
  return (
    <li className="flex flex-col gap-2 py-4">
      <p lang={htmlLang(language)} className="text-xl whitespace-pre-wrap wrap-anywhere">
        {said}
      </p>
      <p className={hint}>
        {[dayOf(day), LANGUAGES[language].english, t.outcomes[outcome], task && t.tasks[task]]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {step === "ask" || step === "busy" ? (
        <AskFirst
          question={t.askDelete}
          yes={t.delete}
          busy={step === "busy"}
          onYes={() => void remove()}
          onNo={() => setStep("no")}
        />
      ) : (
        <button type="button" onClick={() => setStep("ask")} className={`${small} self-start`}>
          {t.delete}
        </button>
      )}
      <Said failed={step === "failed" ? t.failed : null} />
    </li>
  );
}

// --- the bench

type Named = "sure" | "maybe" | "no";
type Match = {
  name: string;
  is_practice: boolean;
  chosen: boolean;
  said: Named;
  heard: Named;
  clear: boolean;
};
type Fit = {
  text: "said" | "heard";
  read_as: string | null;
  pattern: keyof typeof t.patterns | null;
  why_not: keyof typeof t.whyNot | null;
};
export type Steps = {
  typed: boolean;
  said: string;
  heard: string;
  rough: boolean;
  language: Language;
  form: string | null;
  form_people: string[];
  matches: Match[];
  danger: number | null;
  danger_from: number;
  found: "danger" | "no_danger" | "unsure";
  at_once: boolean;
  speaks: boolean;
  why_not: keyof typeof t.whyNot | null;
  fits: Fit[];
  took: { write: number | null; check: number; decide: number };
  card: Card | null;
};

/** One sentence, step by step. Nothing is done, saved, counted or logged. */
function Bench() {
  const [language, setLanguage] = useState<Language>("en");
  const [text, setText] = useState("");
  const [steps, setSteps] = useState<Steps | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const query = `timezone=${encodeURIComponent(ownZone())}&language=${language}`;

  async function hear(clip: Blob) {
    setSteps(null);
    setFailed(false);
    setSteps(await api<Steps>(`/api/elephant/hear?${query}`, { method: "POST", body: clip }));
  }

  async function read(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(false);
    setSteps(null);
    try {
      const json = { said: text };
      setSteps(await api<Steps>(`/api/elephant/read?${query}`, { method: "POST", json }));
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p className={hint}>{t.benchAbout}</p>
      <label className="flex flex-col gap-2">
        <span className={label}>{t.language}</span>
        <select
          value={language}
          onChange={(event) => setLanguage(event.target.value as Language)}
          className={field}
        >
          {ALL_LANGUAGES.map((one) => (
            <option key={one} value={one}>
              {LANGUAGES[one].english}
            </option>
          ))}
        </select>
        <span className={hint}>{t.languageHint}</span>
      </label>
      {/* The same as on Today, so its own few words are in the language of the owner's screens. */}
      <RecordIt atOnce calm seconds={SECONDS} start={t.say} save={t.say} saving={t.working} onSave={hear} />
      <form onSubmit={read} className="flex flex-col gap-3">
        <label className="flex flex-col gap-2">
          <span className={label}>{t.type}</span>
          <input
            type="text"
            required
            maxLength={LONGEST}
            value={text}
            onChange={(event) => setText(event.target.value)}
            className={field}
          />
          <span className={hint}>{t.typeHint}</span>
        </label>
        <button type="submit" disabled={busy || !text.trim()} className={secondary}>
          {busy ? t.working : t.read}
        </button>
      </form>
      <Said failed={failed ? t.failed : null} />
      {steps && <Shown steps={steps} />}
    </>
  );
}

function Step({ name, took, children }: { name: string; took?: number | null; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-2 border-t border-foreground/10 pt-3">
      <h3 className={label}>
        {name}
        {typeof took === "number" && <span className="font-normal text-muted"> · {t.ms(took)}</span>}
      </h3>
      {children}
    </section>
  );
}

function Words({ children }: { children: string }) {
  return (
    <p lang={langOf(children)} className="text-xl wrap-anywhere">
      “{children}”
    </p>
  );
}

/** The bench knows nothing of Today, which has the suggestion. */
function saysOf(card: Card) {
  if (card.outcome === "danger") return en.tell.danger;
  const suggested = card.task === "suggest" || (card.task === "not_today" && !card.person);
  if (card.outcome === "card" && suggested) return t.fromToday;
  return hisAnswer({ ...card, checked: true }, null, en) ?? t.noText;
}

function Shown({ steps }: { steps: Steps }) {
  const { typed, said, heard, matches, fits, took, card, why_not, at_once, danger } = steps;
  return (
    <div role="status" className="flex flex-col gap-5">
      <Step name={t.written} took={took.write}>
        {typed && <p className="text-lg">{t.leftOut}</p>}
        {!typed && <p className={hint}>{steps.rough ? t.rough : t.tidied}</p>}
        <Words>{said}</Words>
        {!typed && (
          <>
            <p className={hint}>{t.raw}</p>
            {heard ? <Words>{heard}</Words> : <p className="text-lg">{t.noRaw}</p>}
          </>
        )}
        <p className={hint}>{t.tookFor(LANGUAGES[steps.language].english)}</p>
      </Step>

      <Step name={t.danger} took={took.check}>
        <p className={`text-lg ${steps.found === "no_danger" ? "" : "font-semibold text-danger"}`}>
          {t.found[steps.found]}
        </p>
        <p className={hint}>
          {danger === null ? t.noAnswer : t.howSure(danger.toFixed(2), steps.danger_from.toFixed(2))}
        </p>
      </Step>

      {!typed && (
        <Step name={t.form}>
          <pre className="rounded-2xl bg-foreground/5 px-4 py-3 text-base whitespace-pre-wrap wrap-anywhere">
            {steps.form ?? t.noForm}
          </pre>
          <p className={hint}>
            {t.formPeople(steps.form_people.map((name, at) => `${at + 1} ${name}`).join(", "))}
          </p>
        </Step>
      )}

      <Step name={t.who} took={took.decide}>
        {steps.found === "danger" && <p className="text-lg">{t.notLooked}</p>}
        {steps.found !== "danger" && matches.length === 0 && <p className="text-lg">{t.nobody}</p>}
        <ul className="flex flex-col gap-2">
          {matches.map((one, at) => (
            <li key={at} className="text-lg wrap-anywhere">
              <span className="font-semibold">{one.name}</span>
              {": "}
              {[
                one.is_practice && t.practice,
                one.chosen && t.chosen,
                typed ? t.named[one.said] : `${t.inTidied} ${t.named[one.said]}`,
                !typed && heard && `${t.inRaw} ${t.named[one.heard]}`,
                one.clear ? t.clear : t.notClear,
              ]
                .filter(Boolean)
                .join(" · ")}
            </li>
          ))}
        </ul>
      </Step>

      <Step name={t.alone}>
        <p className="text-lg font-semibold">
          {typed ? t.onlyShape : at_once ? t.wouldDo : t.wouldAsk}
        </p>
        {why_not && <p className="text-lg">{t.whyNot[why_not]}</p>}
        {fits.map((fit) => (
          <div key={fit.text} className="text-lg wrap-anywhere">
            {!typed && <p className={hint}>{fit.text === "said" ? t.inTidied : t.inRaw}</p>}
            {fit.read_as && <p lang={langOf(fit.read_as)}>“{fit.read_as}”</p>}
            <p>{fit.pattern ? t.fits(t.patterns[fit.pattern]) : t.fitsNone}</p>
          </div>
        ))}
        {!steps.speaks && <p className={hint}>{t.silentNow}</p>}
      </Step>

      <Step name={t.card}>
        {card ? (
          <>
            <p className="text-lg">
              {[t.outcomes[card.outcome], card.task && t.tasks[card.task]].filter(Boolean).join(" · ")}
            </p>
            <p className="text-xl font-semibold wrap-anywhere">
              {saysOf(card)}
            </p>
            {!card.checked && <p className="text-lg text-danger">{en.tell.inDanger}</p>}
            {(card.could_be ?? []).length > 0 && (
              <p className={hint}>{t.couldBe(card.could_be!.map(({ name }) => name).join(", "))}</p>
            )}
          </>
        ) : (
          <p className="text-lg">{t.noCard}</p>
        )}
      </Step>
    </div>
  );
}
