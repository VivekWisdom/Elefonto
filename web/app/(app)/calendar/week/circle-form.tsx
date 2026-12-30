"use client";

import { type FormEvent, useRef, useState } from "react";
import { above, Column, sheet } from "@/components/columns";
import { Confirm } from "@/components/confirm";
import { Foot } from "@/components/foot";
import { useWords } from "@/components/screens";
import { UsualTimes } from "@/components/times-editor";
import { api, limitReached } from "@/lib/api";
import { circleIsGone } from "@/lib/family/kept";
import type { Person } from "@/lib/people";
import { ownZone } from "@/lib/times";
import { chip, field, heading, hint, label, primary, quiet } from "@/lib/ui";
import {
  type Circle,
  type Kind,
  kindName,
  LONGEST_ABOUT,
  MOST_BUSY,
  MOST_PEOPLE,
  problemInCircle,
} from "@/lib/week";
import { Callers, Members } from "./who-is-in";

const KINDS: Kind[] = ["family", "friends", "club"];

type Props = {
  circle?: Circle;
  /** Of one that is there: who is in it, or the rest. A new one asks for both. */
  part?: "people" | "rest";
  /** Everyone who can be in a group. */
  people: Person[];
  /** With the number of a new one. */
  onDone: (made?: number) => void;
  onCancel?: () => void;
};

export function CircleForm({ circle, part, people, onDone, onCancel }: Props) {
  const words = useWords();
  const t = words.family;
  const [kind, setKind] = useState<Kind>(circle?.kind ?? "family");
  const [name, setName] = useState(circle?.name ?? "");
  const [about, setAbout] = useState(circle?.about ?? "");
  // null until the user has ticked something: a new family starts with everyone, if they aren't too many.
  const [picked, setPicked] = useState(circle && !circle.everyone ? circle.people : null);
  const [allCallers, setCallers] = useState(circle?.callers ?? []);
  const [matches, setMatches] = useState(circle?.busy ?? []);
  const theirs = useRef<HTMLDetailsElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const startsWithAll = circle ? circle.everyone : kind === "family" && people.length <= MOST_PEOPLE;
  const isIn = (id: number) => (picked ? picked.includes(id) : startsWithAll);
  const members = people.filter(({ id }) => isIn(id));
  const callers = allCallers.filter(({ person_id: id }) => id === null || members.some((one) => one.id === id));
  // Without anyone left in it, or with too many, nothing about it can be saved before someone is chosen.
  const [mustChoose] = useState(!members.length || members.length > MOST_PEOPLE);
  const asksWho = part !== "rest" || mustChoose;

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
    const problem = problemInCircle({ busy: club, callers }, words);
    if (problem) {
      // It says what is wrong, and this shows where.
      const fold = problem.where === "callers" ? theirs.current : null;
      fold?.setAttribute("open", "");
      fold?.scrollIntoView({ block: "nearest" });
      return setError(problem.text);
    }
    if (!members.length) return setError(words.circles.pickSome);
    if (members.length > MOST_PEOPLE) return setError(words.circles.tooMany);
    const json = {
      name,
      about,
      timezone: ownZone(),
      // An older family without a list stays everyone until the user changes who is in it.
      people: circle?.everyone && !picked ? null : members.map(({ id }) => id),
      callers: callers.map(({ key, person_id, free }) => (person_id === null ? { key } : { person_id, free })),
      busy: club,
    };
    void run(async () => {
      if (circle) await api(`/api/circles/${circle.id}`, { method: "PUT", json });
      else return api<Circle>("/api/circles", { method: "POST", json: { ...json, kind } });
    });
  }

  return (
    <>
      <Column className={circle && part !== "people" ? sheet : `${above} ${sheet}`}>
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
                      onChange={() => {
                        setKind(one);
                        setPicked(null); // a family starts with everyone, the others with nobody
                      }}
                    />
                    {kindName(one, words)}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          {part !== "people" && (
            <>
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
              <label className="flex flex-col gap-2">
                <span className={label}>{words.circles.about}</span>
                <span className={hint}>{words.circles.aboutHint}</span>
                <textarea
                  rows={2}
                  maxLength={LONGEST_ABOUT}
                  autoComplete="off"
                  value={about}
                  onChange={(event) => setAbout(event.target.value)}
                  className={`${field} py-3`}
                />
              </label>
            </>
          )}

          {asksWho && (
            <Members people={people} chosen={members.map(({ id }) => id)} onChange={setPicked} />
          )}

          {kind === "club" && part !== "people" && (
            <section className="flex flex-col gap-3">
              <h2 className={heading}>{words.circles.busy}</h2>
              <p className={hint}>{words.circles.busyHint}</p>
              {/* With as many as there may be, the editor's own button for one more is gone. */}
              <div
                data-busy
                className={`flex flex-col gap-3 ${matches.length >= MOST_BUSY ? "[&>button]:hidden" : ""}`}
              >
                <UsualTimes value={matches} onChange={setMatches} />
              </div>
            </section>
          )}

          {asksWho && (members.length > 0 || callers.length > 0) && (
            <Callers ref={theirs} people={members} callers={callers} onChange={setCallers} />
          )}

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
      </Column>
      {circle && part !== "people" && (
        <Column>
          <Confirm
            ask={t.deleteCircle}
            warning={t.deleteWarning}
            confirm={t.deleteCircle}
            busy={busy}
            onConfirm={() =>
              run(async () => {
                await api(`/api/circles/${circle.id}`, { method: "DELETE" });
                circleIsGone(circle.id);
              })
            }
          />
        </Column>
      )}
    </>
  );
}
