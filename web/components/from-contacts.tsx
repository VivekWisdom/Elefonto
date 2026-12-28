"use client";

import { memo, useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { apiHere, explain, useLoad } from "@/lib/api";
import {
  addTicked,
  calledOf,
  canPickContacts,
  type FromPhone,
  hasName,
  pickContacts,
  type Row,
  tidy,
} from "@/lib/contacts";
import { goOnHere } from "@/lib/focus";
import { type Added, canInvite } from "@/lib/invitation";
import { likelyCallLanguage, type Me, type Person } from "@/lib/people";
import { askVersion, type Picked } from "@/lib/phone-app";
import { ownZone } from "@/lib/times";
import { back, field, heading, hint, label, primary, quiet, secondary } from "@/lib/ui";
import { readContactFile } from "@/lib/vcf";
import { Chevron } from "./chevron";
import { Fold } from "./fold";
import { Foot } from "./foot";
import { InviteAdded } from "./invite-added";
import { GoogleSignIn } from "./keep-space";
import { useWords } from "./screens";

const never = () => () => {};
const MANY = 20; // from here on there is a search box

type Props = {
  /** They are saved. Invitations can still follow, here. */
  onAdded?: () => void;
  /** The user is through with this. */
  onDone?: (people: Person[]) => void;
  /** Picking has begun or ended, for what stands around it. */
  onOpen?: (open: boolean) => void;
  /** On a page with the tabs below. */
  aboveTabs?: boolean;
};

/**
 * Many people at once, from the phone's contacts or else from a contact file, to be invited. Nothing
 * is asked about each of them. Everyone the phone gave us stays in this page, and only the names of
 * those who are ticked leave it. Adding someone is never their consent: accepting is.
 */
export function FromContacts({ onAdded, onDone, onOpen, aboveTabs }: Props) {
  const words = useWords();
  const t = words.account;
  const picker = useSyncExternalStore(never, canPickContacts, () => null);
  const [rows, setRows] = useState<Row[]>([]);
  const [wanted, setWanted] = useState("");
  /** They are ticked, and now the user says what each of them is called. */
  const [naming, setNaming] = useState(false);
  const [adults, setAdults] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  const [refused, setRefused] = useState(false);
  /** With their numbers, which stay in this page. */
  const [added, setAdded] = useState<Added[]>([]);
  const [step, setStep] = useState<"start" | "sign-in" | "invite">("start");
  const [version, setVersion] = useState<string | null>(null);
  const stop = useRef(() => {});
  const { data: me } = useLoad<Me>("/api/me");
  useEffect(() => () => stop.current(), []);
  useEffect(() => askVersion(setVersion), []);

  const open = rows.length > 0 || step !== "start";
  useEffect(() => onOpen?.(open), [open, onOpen]);

  const tick = useCallback(
    (at: number, ticked: boolean) =>
      setRows((now) => now.map((row, one) => (one === at ? { ...row, ticked } : row))),
    [],
  );

  if (picker === null) return null; // not known before the page is awake

  function show({ people, chosen, allowed }: FromPhone) {
    setWanted("");
    setFailed(null);
    setRefused(!allowed);
    // Whoever was chosen in the phone's own picker needn't be ticked again. An older app gives one
    // person each time, so the ones before stay.
    setRows((before) => {
      const kept = chosen ? before : [];
      const known = new Set(kept.map((one) => `${one.name}\n${one.phone}`));
      const more = people.filter((one) => !known.has(`${one.name}\n${one.phone}`));
      return [...kept, ...more.map((one) => ({ ...one, ticked: chosen }))];
    });
  }

  function call(row: Row, called: string) {
    setRows((now) => now.map((one) => (one === row ? { ...one, called } : one)));
  }

  function pick() {
    setStep("start");
    stop.current();
    stop.current = pickContacts(show, version);
  }

  async function add(event: React.FormEvent) {
    event.preventDefault();
    const send = apiHere(); // many take a while
    setBusy(true);
    setFailed(null);
    const saved = [...added];
    let left = rows;
    try {
      await addTicked(
        rows,
        { language: likelyCallLanguage(me ?? undefined), timezone: ownZone() },
        (json) => send<Person>("/api/people", { method: "POST", json }),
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
    setNaming(false);
    setAdults(false);
    if (!saved.length) return;
    setAdded(saved);
    onAdded?.();
    if (me?.signed_in) setStep("invite");
    else finish(saved);
  }

  function finish(all: Added[]) {
    setStep("start");
    setAdded([]);
    onDone?.(all.map(({ person }) => person));
  }

  if (step === "invite" && me) {
    return <InviteAdded me={me} people={added} onDone={() => finish(added)} aboveTabs={aboveTabs} />;
  }
  if (step === "sign-in") {
    // Before picking: signing in opens the page anew, and the numbers are only in the page.
    return (
      <section className="flex flex-col gap-4">
        <h2 ref={goOnHere} tabIndex={-1} className={`${heading} outline-none`}>
          {t.contacts}
        </h2>
        <p className="text-xl">{t.signIn}</p>
        <GoogleSignIn className={primary} />
        <button type="button" onClick={() => setStep("start")} className={quiet}>
          {words.cancel}
        </button>
      </section>
    );
  }
  if (!rows.length) {
    if (!picker) return <ContactFile onRead={(people) => show({ people, chosen: false, allowed: true })} />;
    return (
      <div className="flex flex-col gap-2">
        <button
          type="button"
          onClick={() => (me && canInvite(me) && !me.signed_in ? setStep("sign-in") : pick())}
          className={secondary}
        >
          {t.contacts}
        </button>
        {refused && (
          <p role="alert" className="text-xl text-danger">
            {t.noAccess}
          </p>
        )}
      </div>
    );
  }
  const chosen = rows.filter((row) => row.ticked);
  const ticked = chosen.length;
  if (naming) {
    return (
      <form onSubmit={add} className="flex flex-col gap-5">
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            setNaming(false);
            setAdults(false); // it was said about these people
          }}
          className={`${back} self-start`}
        >
          <Chevron back />
          {words.back}
        </button>
        <h2 ref={goOnHere} tabIndex={-1} className={`${heading} outline-none`}>
          {t.names}
        </h2>
        <div className="flex flex-col gap-5 wide:grid wide:grid-cols-2 wide:gap-x-8">
          {chosen.map((row) => (
            <label key={`${row.name} ${row.phone}`} className="flex flex-col gap-2">
              {/* As in their contacts, so it is clear who is meant. */}
              <span className={`${hint} wrap-anywhere`}>{[row.name, row.phone].filter(Boolean).join(" · ")}</span>
              <input
                type="text"
                required
                maxLength={40}
                readOnly={busy} // what is being saved is what stands here
                value={row.called ?? row.name}
                onChange={(event) => call(row, event.target.value)}
                autoComplete="off"
                className={field}
              />
            </label>
          ))}
        </div>
        <Foot aboveTabs={aboveTabs}>
          {failed !== null && (
            <p role="alert" className="text-xl text-danger">
              {explain(failed, words.nameDidntSave, words)}
            </p>
          )}
          <label className="flex min-h-12 cursor-pointer items-center gap-4 text-lg">
            <input
              type="checkbox"
              checked={adults}
              disabled={busy}
              onChange={(event) => setAdults(event.target.checked)}
              className="size-7 shrink-0 accent-accent"
            />
            {t.everyoneAdult}
          </label>
          <button
            type="submit"
            disabled={busy || !adults || !chosen.every(calledOf)}
            className={primary}
          >
            {busy ? words.oneMoment : `${me?.signed_in ? t.addInvite : words.addThem} · ${ticked}`}
          </button>
        </Foot>
      </form>
    );
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        setNaming(true);
      }}
      className="flex flex-col gap-5"
    >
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
              <OneContact key={`${row.name} ${row.phone}`} row={row} at={at} onTick={tick} />
            ),
        )}
      </ul>
      {picker && rows.every((row) => row.ticked) && (
        <button type="button" disabled={busy} onClick={pick} className={secondary}>
          {t.contacts}
        </button>
      )}
      <p className={hint}>{t.younger}</p>
      <button type="button" disabled={busy} onClick={() => next(added)} className={quiet}>
        {words.cancel}
      </button>
      {ticked > 0 && (
        <Foot aboveTabs={aboveTabs}>
          <button type="submit" className={primary}>
            {`${words.next} · ${ticked}`}
          </button>
        </Foot>
      )}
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

/**
 * On its own, so that ticking one of thousands doesn't draw them all again. The browser skips the
 * ones that aren't on the screen.
 */
const OneContact = memo(function OneContact({
  row,
  at,
  onTick,
}: {
  row: Row;
  at: number;
  onTick: (at: number, ticked: boolean) => void;
}) {
  return (
    <li className="[contain-intrinsic-size:auto_5rem] [content-visibility:auto]">
      <label className="flex min-h-12 cursor-pointer items-center gap-4 py-3 text-xl">
        <input
          type="checkbox"
          checked={row.ticked}
          onChange={(event) => onTick(at, event.target.checked)}
          className="size-7 shrink-0 accent-accent"
        />
        <span className="min-w-0 wrap-anywhere">
          <span className="font-semibold">{row.name}</span>
          <span className={`block ${hint}`}>{row.phone}</span>
        </span>
      </label>
    </li>
  );
});
