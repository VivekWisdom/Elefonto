"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { sheet } from "@/components/columns";
import { Marked } from "@/components/marked";
import { useOwnQuestion } from "@/components/one-question";
import { useWords } from "@/components/screens";
import { api, limitReached, useLoad } from "@/lib/api";
import type { Person } from "@/lib/people";
import { dateIn, laterDate, ownZone } from "@/lib/times";
import { card, field, heading, hint, label, primary, quiet, secondary } from "@/lib/ui";
import {
  type Change,
  changeText,
  type Circle,
  everyoneIn,
  keyOf,
  ownCalls,
  type Plan,
  planText,
  questions,
  type Used,
  whenOf,
  YOU,
} from "@/lib/week";
import { SayChange } from "./say-change";

type Plans = { in_use: Plan | null; draft: Plan | null; can_say: boolean };
type Props = {
  circle: Circle;
  people: Person[];
  /** Someone in it is in no plan, being under 18 or without a yes. */
  skips?: boolean;
  onEdit: () => void;
};

/** One circle and its week. A new plan changes nothing until the user chooses it. */
export function CirclePlan({ circle, people, skips, onEdit }: Props) {
  const words = useWords();
  const t = words.family;
  const path = `/api/circles/${circle.id}/plan`;
  const { data, failed, reload } = useLoad<Plans>(path);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [changing, setChanging] = useState(false);
  const router = useRouter();

  if (!data) return failed ? <p className="text-xl text-danger">{words.loadFailed}</p> : null;
  const { in_use, draft, can_say } = data;
  const plan = draft ?? in_use;

  async function run(request: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await request();
      reload();
    } catch (reason) {
      setError(limitReached(reason, words) ?? t.sayFailed);
    } finally {
      setBusy(false);
    }
  }

  function make(changes: Change[], fresh = false) {
    setChanging(false);
    void run(() => api(path, { method: "POST", json: { timezone: ownZone(), changes, fresh } }));
  }

  function choose({ id }: Plan) {
    void run(async () => {
      const json = { id, asks: questions(words) };
      const { day, yours, others } = await api<Used>(`${path}/use`, { method: "POST", json });
      if (day) router.push(`/calendar?day=${day}&yours=${yours}&others=${others}`);
    });
  }

  const makePlan = (
    <div className="flex flex-col items-start gap-2">
      <button type="button" disabled={busy} className={`${secondary} w-auto! px-8`} onClick={() => make([], true)}>
        {t.makePlan}
      </button>
      <p className={hint}>
        <Marked text={words.circles.times}>
          {(text) => (
            <Link href="/settings" className="inline-block py-2 underline underline-offset-4">
              {text}
            </Link>
          )}
        </Marked>
      </p>
    </div>
  );
  // On a wide screen it stands beside the plan, under who is in the group.
  const editCircle = (
    <button type="button" disabled={busy} className={`${quiet} self-start wide:hidden`} onClick={onEdit}>
      {t.editCircle}
    </button>
  );
  return (
    <section className={`flex flex-col gap-4 ${plan ? card : ""} ${sheet}`}>
      <h2 className={heading}>{draft ? t.newPlan : t.weekTitle}</h2>
      {!plan && <p className="text-xl">{words.circles.noPlan}</p>}
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      {plan && (
        <>
          <Lines plan={plan} />
          <Changed circle={circle} people={people} plan={plan} busy={busy} onChange={make} />
        </>
      )}
      {/* Without it, "nobody's turn" would sound as if there were nothing to do about it. */}
      {(skips || (plan && !plan.lines.length)) && <p className={hint}>{t.whoCounts}</p>}
      {draft ? (
        <>
          <button type="button" disabled={busy} className={primary} onClick={() => choose(draft)}>
            {t.usePlan}
          </button>
          {in_use && (
            <button
              type="button"
              disabled={busy}
              className={secondary}
              onClick={() => run(() => api(`${path}/draft`, { method: "DELETE" }))}
            >
              {t.keepOld}
            </button>
          )}
        </>
      ) : in_use ? (
        in_use.lines.length > 0 && <SharePlan text={planText(in_use, words)} />
      ) : (
        makePlan
      )}
      {plan && !changing && (
        <button type="button" disabled={busy} className={quiet} onClick={() => setChanging(true)}>
          {t.change}
        </button>
      )}
      {plan && changing && (
        <div className="flex flex-col gap-6 rounded-2xl border-2 border-foreground/20 p-4">
          <ChangeMore
            circle={circle}
            people={people}
            plan={plan}
            path={can_say ? path : null}
            onPlan={reload}
            busy={busy}
            onChange={make}
          />
          {!draft && makePlan}
          {editCircle}
          <button type="button" className={quiet} onClick={() => setChanging(false)}>
            {words.cancel}
          </button>
        </div>
      )}
      {!plan && editCircle}
    </section>
  );
}

function Lines({ plan }: { plan: Plan }) {
  const words = useWords();
  const t = words.family;
  const asks = questions(words);
  const own = ownCalls(plan);
  return (
    <>
      {!plan.lines.length && <p className="text-xl">{t.noCalls}</p>}
      <ol className="flex flex-col divide-y divide-foreground/10">
        {plan.lines.map((line, at) => (
          <li key={`${line.person_id} ${line.date}`} className="flex flex-col gap-1 py-3 text-xl">
            <p className={hint}>{whenOf(line, words)}</p>
            <p className="font-semibold">
              {line.caller === YOU ? t.youCall(line.name) : t.theyCall(line.caller_name, line.name)}
            </p>
            {!line.time && <p>{t.askTime}</p>}
            {/* What the others may ask is in the text that is sent to them. */}
            {line.caller === YOU &&
              (own.has(at) ? (
                <OwnCallAsk personId={line.person_id} fixed={asks[line.ask]} />
              ) : (
                asks[line.ask] && <p>{t.ask(asks[line.ask])}</p>
              ))}
          </li>
        ))}
      </ol>
      {plan.left_out.map((name) => (
        <p key={name} className={hint}>
          {t.leftOut(name)}
        </p>
      ))}
    </>
  );
}

/** One of the user's own calls. A question made from a recap shows here and nowhere else in a plan:
 * what is saved, sent or told to the agent has the fixed one. */
function OwnCallAsk({ personId, fixed }: { personId: number; fixed?: string }) {
  const words = useWords();
  const own = useOwnQuestion(personId, true);
  const question = own?.question ?? fixed;
  return (
    question && (
      <div>
        <p>{words.family.ask(question)}</p>
        {own && <p className={hint}>{words.question.byAi}</p>}
      </div>
    )
  );
}

type ChangedProps = {
  circle: Circle;
  people: Person[];
  plan: Plan;
  busy: boolean;
  onChange: (changes: Change[]) => void;
};

/** What has been changed, each with a way back. */
function Changed({ circle, people, plan, busy, onChange }: ChangedProps) {
  const words = useWords();
  const everyone = everyoneIn(circle, people, words);
  const nameOf = (key: string) => everyone.find((one) => one.key === key)?.name ?? "";
  // Only a caller hands calls over, so it needs no word about which of the two they are.
  const plainName = (key: string) => everyone.find((one) => one.key === key)?.plain ?? "";
  if (!plan.changes.length) return null;
  return (
    <ul className="flex flex-col gap-1 text-xl">
      {plan.changes.map((change, at) => {
        const text = changeText(change, change.to ? plainName : nameOf, plan, words);
        return (
          nameOf(keyOf(change)) && (
            <li key={text} className="flex flex-wrap items-center gap-x-4">
              <span>
                {text}
                {plan.not_everywhere.includes(at) && (
                  <span className={`block ${hint}`}>{words.family.notEverywhere}</span>
                )}
              </span>
              <button
                type="button"
                disabled={busy}
                aria-label={`${words.moment.remove}: ${text}`}
                className={quiet}
                onClick={() => onChange(plan.changes.filter((one) => one !== change))}
              >
                {words.moment.remove}
              </button>
            </li>
          )
        );
      })}
    </ul>
  );
}

type ChangeMoreProps = ChangedProps & {
  /** Where a change in the user's own words goes, or null while that is off. */
  path: string | null;
  onPlan: () => void;
};

/** How to change more: in words or by buttons. */
function ChangeMore({ circle, people, plan, path, onPlan, busy, onChange }: ChangeMoreProps) {
  const words = useWords();
  const t = words.family;
  const [who, setWho] = useState("");
  const [until, setUntil] = useState(plan.starts);
  const everyone = everyoneIn(circle, people, words);
  const today = dateIn(ownZone());

  return (
    <>
      {path && <SayChange path={path} plan={plan} everyone={everyone} onPlan={onPlan} />}
      <form
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          const change: Change = who.startsWith("p")
            ? { until, person_id: Number(who.slice(1)) }
            : { until, caller: who };
          // A wish or a handover of theirs stays.
          const others = plan.changes.filter((one) => keyOf(one) !== who || one.part || one.to);
          onChange([...others, change]);
        }}
      >
        <label className="flex flex-col gap-2">
          <span className={label}>{t.whoIsAway}</span>
          <select
            required
            value={who}
            onChange={(event) => setWho(event.target.value)}
            className={field}
          >
            <option value="" disabled>
              {words.personForm.choose}
            </option>
            {everyone.map(({ key, name }) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex min-w-0 flex-col gap-2">
          <span className={label}>{t.untilWhen}</span>
          <input
            type="date"
            required
            value={until}
            min={today}
            max={laterDate(today, 60)}
            onChange={(event) => setUntil(event.target.value)}
            className={`${field} min-w-0`}
          />
        </label>
        <button type="submit" disabled={busy} className={secondary}>
          {t.newPlan}
        </button>
      </form>
    </>
  );
}

/** The user sends it from their own phone. */
function SharePlan({ text }: { text: string }) {
  const words = useWords();
  const t = words.family;
  const [copied, setCopied] = useState(false);
  const [menuFailed, setMenuFailed] = useState(false);
  const hasMenu = typeof navigator.share === "function" && !menuFailed;

  async function share() {
    try {
      await navigator.share({ text });
    } catch (reason) {
      // Closing the menu without sending is a choice, not an error.
      if (!(reason instanceof DOMException && reason.name === "AbortError")) setMenuFailed(true);
    }
  }

  return hasMenu ? (
    <button type="button" className={secondary} onClick={share}>
      {t.sharePlan}
    </button>
  ) : (
    <button
      type="button"
      className={secondary}
      onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}
    >
      {copied ? words.copied : words.askFirst.copyMessage}
    </button>
  );
}
