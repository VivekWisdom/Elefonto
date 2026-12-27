"use client";

import { memo, useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { zoneText } from "@/app/(app)/people/person-form";
import { api, explain, useLoad } from "@/lib/api";
import {
  addTicked,
  canPickContacts,
  type Details,
  hasName,
  pickContacts,
  type Row,
  tidy,
} from "@/lib/contacts";
import { goOnHere } from "@/lib/focus";
import { type Added, canInvite, mayBeInvited } from "@/lib/invitation";
import {
  AGE_GROUPS,
  likelyCallLanguage,
  type Me,
  type Person,
  RELATIONS,
  relationName,
} from "@/lib/people";
import type { Picked } from "@/lib/phone-app";
import { INDIA, ownZone, zoneName } from "@/lib/times";
import { field, heading, hint, label, primary, quiet, secondary } from "@/lib/ui";
import { readContactFile } from "@/lib/vcf";
import { Choice } from "./choice";
import { Fold } from "./fold";
import { InviteAdded } from "./invite-added";
import { useWords } from "./screens";

const never = () => () => {};
const UNKNOWN: Details = { relation: "", age_group: "", timezone: "" };
const MANY = 20; // from here on there is a search box

type Props = {
  /** They are saved. Invitations can still follow, here. */
  onAdded?: () => void;
  /** The user is through with this. */
  onDone?: (people: Person[]) => void;
};

/**
 * Adding people from the phone's contacts, where the phone offers a picker, or else from a contact
 * file. Nothing is ticked, and nothing leaves this page, before the user chooses. Adding someone is
 * never their consent.
 */
export function FromContacts({ onAdded, onDone }: Props) {
  const words = useWords();
  const t = words.account;
  const picker = useSyncExternalStore(never, canPickContacts, () => null);
  const [rows, setRows] = useState<Row[]>([]);
  const [wanted, setWanted] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  /** With their numbers, which stay in this page. */
  const [added, setAdded] = useState<Added[]>([]);
  const [inviting, setInviting] = useState(false);
  const stop = useRef(() => {});
  const { data: me } = useLoad<Me>("/api/me");
  useEffect(() => () => stop.current(), []);

  const change = useCallback(
    (at: number, values: Partial<Row>) =>
      setRows((now) => now.map((row, one) => (one === at ? { ...row, ...values } : row))),
    [],
  );

  if (picker === null) return null; // not known before the page is awake

  function show(people: Picked[]) {
    setWanted("");
    setFailed(null);
    setRows(people.map((one) => ({ ...one, ...UNKNOWN, ticked: false })));
  }

  function pick() {
    stop.current();
    stop.current = pickContacts(show);
  }

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(null);
    const saved = [...added];
    let left = rows;
    try {
      await addTicked(
        rows,
        likelyCallLanguage(me ?? undefined),
        (json) => api<Person>("/api/people", { method: "POST", json }),
        (row, person) => {
          saved.push({ person, phone: row.phone });
          left = left.filter((one) => one !== row);
        },
      );
      next(saved);
    } catch (reason) {
      setAdded(saved);
      setRows(left);
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  /** Some may be saved already when the user cancels the rest. */
  function next(saved: Added[]) {
    setRows([]);
    if (!saved.length) return;
    setAdded(saved);
    onAdded?.();
    if (me && canInvite(me) && mayBeInvited(saved).length) setInviting(true);
    else finish(saved);
  }

  function finish(all: Added[]) {
    setInviting(false);
    setAdded([]);
    onDone?.(all.map(({ person }) => person));
  }

  if (inviting && me) {
    return <InviteAdded me={me} people={added} onDone={() => finish(added)} />;
  }
  if (!rows.length) {
    return picker ? (
      <button type="button" onClick={pick} className={secondary}>
        {t.contacts}
      </button>
    ) : (
      <ContactFile onRead={show} />
    );
  }
  return (
    <form onSubmit={add} className="flex flex-col gap-5">
      <h2 ref={goOnHere} tabIndex={-1} className={`${heading} outline-none`}>
        {t.tick}
      </h2>
      <p className={hint}>{t.tickAbout}</p>
      {rows.length > MANY && (
        <label className="flex flex-col gap-2">
          <span className={label}>{words.contactFile.find}</span>
          <input
            type="search"
            value={wanted}
            onChange={(event) => setWanted(event.target.value)}
            onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
            autoComplete="off"
            className={field}
          />
        </label>
      )}
      <ul className="flex flex-col divide-y divide-foreground/10">
        {rows.map(
          // Whoever is ticked stays in view, or the user could add someone they no longer see.
          (row, at) =>
            (row.ticked || hasName(row, wanted)) && (
              <OneContact key={`${row.name} ${row.phone}`} row={row} at={at} onChange={change} />
            ),
        )}
      </ul>
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, words.nameDidntSave, words)}
        </p>
      )}
      <button type="submit" disabled={busy || !rows.some((row) => row.ticked)} className={primary}>
        {busy ? words.oneMoment : words.addThem}
      </button>
      <button type="button" disabled={busy} onClick={() => next(added)} className={quiet}>
        {words.cancel}
      </button>
    </form>
  );
}

/** For an iPhone and a computer, whose browsers have no picker. The file is read right here. */
function ContactFile({ onRead }: { onRead: (people: Picked[]) => void }) {
  const words = useWords();
  const t = words.contactFile;
  const [empty, setEmpty] = useState(false);

  async function read(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    const people = tidy(await readContactFile(file));
    input.value = ""; // so that the same file can be chosen again
    setEmpty(!people.length);
    if (people.length) onRead(people);
  }

  return (
    <div className="flex flex-col gap-2">
      <label
        className={`${secondary} relative cursor-pointer has-focus-visible:outline-4 has-focus-visible:outline-offset-4 has-focus-visible:outline-foreground`}
      >
        <input
          type="file"
          accept=".vcf,.vcard,text/vcard,text/x-vcard,text/directory"
          onChange={(event) => void read(event.currentTarget)}
          className="absolute inset-0 cursor-pointer opacity-0"
        />
        {t.choose}
      </label>
      {empty && (
        <p role="alert" className="text-xl text-danger">
          {t.empty}
        </p>
      )}
      <Fold title={words.declutter.help}>
        <p className="text-xl">{t.how}</p>
      </Fold>
    </div>
  );
}

/** On its own, so that ticking one of thousands doesn't draw them all again. */
const OneContact = memo(function OneContact({
  row,
  at,
  onChange,
}: {
  row: Row;
  at: number;
  onChange: (at: number, values: Partial<Row>) => void;
}) {
  return (
    <li className="flex flex-col gap-4 py-4">
      <label className="flex min-h-12 cursor-pointer items-center gap-4 text-xl">
        <input
          type="checkbox"
          checked={row.ticked}
          onChange={(event) => onChange(at, { ticked: event.target.checked })}
          className="size-7 shrink-0 accent-accent"
        />
        <span className="min-w-0 wrap-anywhere">
          <span className="font-semibold">{row.name}</span>
          <span className={`block ${hint}`}>{row.phone}</span>
        </span>
      </label>
      {row.ticked && <About row={row} onChange={(values) => onChange(at, values)} />}
    </li>
  );
});

function About({ row, onChange }: { row: Row; onChange: (values: Partial<Row>) => void }) {
  const words = useWords();
  const t = words.personForm;
  const mine = ownZone();
  const zones = [...new Set([mine, INDIA, ...Intl.supportedValuesOf("timeZone").map(zoneName)])];
  return (
    <>
      <Choice
        name={t.relation}
        value={row.relation}
        onChange={(relation) => onChange({ relation })}
      >
        {RELATIONS.map((one) => (
          <option key={one} value={one}>
            {relationName(one, words)}
          </option>
        ))}
      </Choice>
      <Choice name={t.age} value={row.age_group} onChange={(age_group) => onChange({ age_group })}>
        {AGE_GROUPS.map((group) => (
          <option key={group} value={group}>
            {t.ages[group]}
          </option>
        ))}
      </Choice>
      <Choice name={t.zone} value={row.timezone} onChange={(timezone) => onChange({ timezone })}>
        {zones.map((one) => (
          <option key={one} value={one}>
            {one === mine || one === INDIA ? zoneText(one, mine, t) : one.replaceAll("_", " ")}
          </option>
        ))}
      </Choice>
    </>
  );
}
