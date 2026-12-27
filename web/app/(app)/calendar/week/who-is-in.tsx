import Link from "next/link";
import { Fold } from "@/components/fold";
import { useWords } from "@/components/screens";
import { UsualTimes } from "@/components/times-editor";
import type { Person } from "@/lib/people";
import { hint, label, quiet } from "@/lib/ui";
import { type Caller, type Kind, MOST_CALLERS, MOST_FRIENDS } from "@/lib/week";

const NEW_PERSON = "/people/new";

function Tick({
  checked,
  disabled,
  onChange,
  children,
}: {
  checked: boolean;
  disabled: boolean;
  onChange: (on: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <label className="flex min-h-12 items-center gap-4 py-1 text-xl">
      <input
        type="checkbox"
        className="size-6 shrink-0 accent-accent"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="min-w-0 wrap-anywhere">{children}</span>
    </label>
  );
}

type MembersProps = {
  kind: Kind;
  people: Person[];
  chosen: number[];
  onChange: (chosen: number[]) => void;
};

/** Ticks for the user's own people. Someone new is added to People first, never here. */
export function Members({ kind, people, chosen, onChange }: MembersProps) {
  const words = useWords();
  const t = words.circles;
  const full = kind !== "family" && chosen.length >= MOST_FRIENDS;
  return (
    <fieldset className="flex flex-col gap-1">
      <legend className={`${label} mb-2`}>{kind === "family" ? t.whoFamily : t.who}</legend>
      {people.map((one) => {
        const isIn = chosen.includes(one.id);
        return (
          <Tick
            key={one.id}
            checked={isIn}
            disabled={!isIn && full}
            onChange={(on) => onChange(on ? [...chosen, one.id] : chosen.filter((id) => id !== one.id))}
          >
            {one.name}
            {(one.may_have_stopped || !one.consent_at) && (
              <span className={`block ${hint}`}>
                {one.may_have_stopped ? words.people.mayHaveStopped : words.people.notAsked}
              </span>
            )}
          </Tick>
        );
      })}
      <Link href={NEW_PERSON} className={`${quiet} flex items-center self-start`}>
        {people.length ? t.missing : t.nobody}
      </Link>
    </fieldset>
  );
}

type CallersProps = {
  /** The ones in the group. */
  people: Person[];
  callers: Caller[];
  onChange: (callers: Caller[]) => void;
  /** To open it when a time in it has to be put right. */
  ref: React.Ref<HTMLDetailsElement>;
};

/** Which of them make calls too, and when they are free. */
export function Callers({ people, callers, onChange, ref }: CallersProps) {
  const t = useWords().family;
  const without = (caller: Caller) => callers.filter((one) => one !== caller);
  return (
    <Fold ref={ref} title={t.callers}>
      <p className={hint}>{t.callersHint}</p>
      {callers
        .filter(({ person_id }) => person_id === null)
        .map((typed) => (
          <div key={typed.key} className="flex flex-wrap items-center gap-x-4 text-xl">
            <span className="min-w-0 wrap-anywhere">{typed.name}</span>
            <button
              type="button"
              aria-label={`${typed.name}. ${t.removeCaller}`}
              className={quiet}
              onClick={() => onChange(without(typed))}
            >
              {t.removeCaller}
            </button>
          </div>
        ))}
      {people.map(({ id, name }) => {
        const caller = callers.find(({ person_id }) => person_id === id);
        return (
          <div key={id} className="flex flex-col gap-3">
            <Tick
              checked={Boolean(caller)}
              disabled={!caller && callers.length >= MOST_CALLERS}
              onChange={() =>
                onChange(
                  caller ? without(caller) : [...callers, { person_id: id, name, free: [] }],
                )
              }
            >
              {name}
            </Tick>
            {caller && (
              <fieldset className="flex flex-col gap-3 border-l-4 border-foreground/10 pl-4">
                <legend className={`${label} mb-2`}>{t.theirs}</legend>
                <UsualTimes
                  anyHour
                  value={caller.free}
                  onChange={(free) =>
                    onChange(callers.map((one) => (one === caller ? { ...one, free } : one)))
                  }
                />
                {!caller.free.length && <p className={hint}>{t.noTimes}</p>}
              </fieldset>
            )}
          </div>
        );
      })}
    </Fold>
  );
}
