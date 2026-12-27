"use client";

import { type FormEvent, useRef, useState } from "react";
import { Confirm } from "@/components/confirm";
import { Fold } from "@/components/fold";
import { Foot } from "@/components/foot";
import { useWords } from "@/components/screens";
import { UsualTimes } from "@/components/times-editor";
import { api, limitReached } from "@/lib/api";
import type { Person } from "@/lib/people";
import { INDIA, ownZone, zoneName } from "@/lib/times";
import { card, chip, field, heading, hint, label, primary, quiet, secondary } from "@/lib/ui";
import {
  type Caller,
  type Circle,
  type Kind,
  kindName,
  MOST_BUSY,
  MOST_CALLERS,
  MOST_FRIENDS,
  problemInCircle,
} from "@/lib/week";

const KINDS: Kind[] = ["family", "friends", "club"];

type Props = {
  circle?: Circle;
  people: Person[];
  /** With the number of a new one. */
  onDone: (made?: number) => void;
  onCancel?: () => void;
};

export function CircleForm({ circle, people, onDone, onCancel }: Props) {
  const words = useWords();
  const t = words.family;
  const [kind, setKind] = useState<Kind>(circle?.kind ?? "family");
  const [name, setName] = useState(circle?.name ?? "");
  const [free, setFree] = useState(circle?.free ?? []);
  const [callers, setCallers] = useState<Caller[]>(circle?.callers ?? []);
  const [chosen, setChosen] = useState(circle?.people ?? []);
  const [matches, setMatches] = useState(circle?.busy ?? []);
  const mine = useRef<HTMLDetailsElement>(null);
  const theirs = useRef<HTMLDetailsElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function change(at: number, to?: Caller) {
    const list = [...callers];
    list.splice(at, 1, ...(to ? [to] : []));
    setCallers(list);
  }

  async function run(request: () => Promise<Circle | undefined | void>) {
    setBusy(true);
    setError(null);
    try {
      const made = await request();
      onDone(made?.id);
    } catch (reason) {
      setError(limitReached(reason, words) ?? words.didntSave);
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    const club = kind === "club" ? matches : [];
    const problem = problemInCircle({ busy: club, free, callers }, words);
    if (problem) {
      // It says what is wrong, and this shows where.
      const fold = { busy: null, mine: mine.current, callers: theirs.current }[problem.where];
      fold?.setAttribute("open", "");
      fold?.scrollIntoView({ block: "nearest" });
      return setError(problem.text);
    }
    const members = kind === "family" ? [] : chosen.filter((id) => people.some((one) => one.id === id));
    const json = { name, timezone: ownZone(), free, callers, people: members, busy: club };
    void run(async () => {
      if (circle) await api(`/api/circles/${circle.id}`, { method: "PUT", json });
      else return api<Circle>("/api/circles", { method: "POST", json: { ...json, kind } });
    });
  }

  return (
    <>
      <form onSubmit={save} className="flex flex-col gap-6">
        {!circle && (
          <fieldset className="flex flex-col gap-3">
            <legend className={`${label} mb-2`}>{t.which}</legend>
            <div className="flex flex-wrap gap-3">
              {KINDS.map((one) => (
                <label key={one} className={chip}>
                  <input
                    type="radio"
                    name="kind"
                    className="sr-only"
                    checked={kind === one}
                    onChange={() => setKind(one)}
                  />
                  {kindName(one, words)}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <label className="flex flex-col gap-2">
          <span className={label}>{t.circleName}</span>
          <input
            required
            maxLength={40}
            autoComplete="off"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className={field}
          />
        </label>

        {kind !== "family" && (
          <fieldset className="flex flex-col gap-3">
            <legend className={`${label} mb-2`}>
              {kind === "club" ? words.circles.who : t.whichFriends}
            </legend>
            {people.map((one) => (
              <label key={one.id} className="flex min-h-12 items-center gap-4 text-xl">
                <input
                  type="checkbox"
                  className="size-6 shrink-0 accent-accent"
                  checked={chosen.includes(one.id)}
                  disabled={!chosen.includes(one.id) && chosen.length >= MOST_FRIENDS}
                  onChange={(event) =>
                    setChosen(
                      event.target.checked
                        ? [...chosen, one.id]
                        : chosen.filter((id) => id !== one.id),
                    )
                  }
                />
                {one.name}
              </label>
            ))}
          </fieldset>
        )}

        {kind === "club" && (
          <section className="flex flex-col gap-3">
            <h2 className={heading}>{words.circles.busy}</h2>
            <p className={hint}>{words.circles.busyHint}</p>
            {/* With as many as there may be, the editor's own button for one more is gone. */}
            <div
              data-busy
              className={`flex flex-col gap-3 ${matches.length >= MOST_BUSY ? "[&>button]:hidden" : ""}`}
            >
              <UsualTimes anyHour value={matches} onChange={setMatches} />
            </div>
          </section>
        )}

        <div>
          <Fold ref={mine} title={t.mine}>
            <UsualTimes anyHour value={free} onChange={setFree} />
            <p className={hint}>{t.noTimes}</p>
          </Fold>
          <Fold ref={theirs} title={t.callers}>
            <p className={hint}>{t.callersHint}</p>
            {callers.map((one, at) => (
              <div key={at} className={`${card} flex flex-col gap-4`}>
                <label className="flex flex-col gap-2">
                  <span className={label}>{t.caller}</span>
                  <input
                    required
                    maxLength={40}
                    autoComplete="off"
                    value={one.name}
                    onChange={(event) => change(at, { ...one, name: event.target.value })}
                    className={field}
                  />
                </label>
                <Zone value={one.timezone} onChange={(timezone) => change(at, { ...one, timezone })} />
                <div className="flex flex-col gap-3">
                  <p className={label}>{t.theirs}</p>
                  <UsualTimes
                    anyHour
                    value={one.free}
                    onChange={(times) => change(at, { ...one, free: times })}
                  />
                </div>
                <button type="button" className={quiet} onClick={() => change(at)}>
                  {t.removeCaller}
                </button>
              </div>
            ))}
            {callers.length < MOST_CALLERS && (
              <button
                type="button"
                className={secondary}
                onClick={() => setCallers([...callers, { name: "", timezone: ownZone(), free: [] }])}
              >
                {t.addCaller}
              </button>
            )}
          </Fold>
        </div>

        <Foot aboveTabs>
          {error && (
            <p role="alert" className="text-xl text-danger">
              {error}
            </p>
          )}
          <button type="submit" disabled={busy} className={primary}>
            {words.save}
          </button>
        </Foot>
        {onCancel && (
          <button type="button" disabled={busy} className={quiet} onClick={onCancel}>
            {words.cancel}
          </button>
        )}
      </form>
      {circle && (
        <Confirm
          ask={t.deleteCircle}
          warning={t.deleteWarning}
          confirm={t.deleteCircle}
          busy={busy}
          onConfirm={() => run(() => api(`/api/circles/${circle.id}`, { method: "DELETE" }))}
        />
      )}
    </>
  );
}

/** Where they live, so that "after 7" means their own evening. */
function Zone({ value, onChange }: { value: string; onChange: (zone: string) => void }) {
  const t = useWords().personForm;
  const likely = [...new Set([value, INDIA, ownZone()])];
  const all = [...new Set(Intl.supportedValuesOf("timeZone").map(zoneName))];
  const option = (zone: string) => (
    <option key={zone} value={zone}>
      {zone.replaceAll("_", " ")}
    </option>
  );
  return (
    <label className="flex flex-col gap-2">
      <span className={label}>{t.zone}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)} className={field}>
        <optgroup label={t.likely}>{likely.map(option)}</optgroup>
        <optgroup label={t.allZones}>
          {all.filter((zone) => !likely.includes(zone)).map(option)}
        </optgroup>
      </select>
    </label>
  );
}
