"use client";

import Link from "next/link";
import { useState } from "react";
import { SendLink } from "@/app/ring/send-link";
import { Confirm } from "@/components/confirm";
import { Fold } from "@/components/fold";
import { GoogleSignIn } from "@/components/keep-space";
import { useWords } from "@/components/screens";
import { api, explain, useLoad } from "@/lib/api";
import { goOnHere } from "@/lib/focus";
import { ANDROID_APP, canInvite } from "@/lib/invitation";
import { accountWords, canWrite, type Me, type Person } from "@/lib/people";
import { ownZone } from "@/lib/times";
import { messageToConnect } from "@/lib/to-them";
import { heading, hint, primary, quiet, secondary } from "@/lib/ui";

type Props = { person: Person; onDone: () => void };

/** Accepting is their yes, so this comes first for an adult who hasn't agreed to anything yet. */
export function invitesFirst(person: Person, me: Me | null) {
  return Boolean(
    me &&
      canInvite(me) &&
      person.is_adult &&
      !person.is_practice &&
      !person.consent_at &&
      person.connection === "none" &&
      !person.stopped &&
      !person.may_have_stopped,
  );
}

export function InviteFirst({ person, me }: { person: Person; me: Me }) {
  const words = useWords();
  const t = words.account;
  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{words.contactFile.invite(person.name)}</h2>
      {person.invited && <p className="text-lg font-semibold text-accent">✓ {t.invited}</p>}
      {me.signed_in ? (
        <Invite person={person} me={me} first />
      ) : (
        <>
          <p className="text-xl">{t.signIn}</p>
          <GoogleSignIn />
        </>
      )}
    </section>
  );
}

/** For two people with an account each. Only accepting an invitation connects them. */
export function Connection({ person, onDone }: Props) {
  const words = useWords();
  const { data: me } = useLoad<Me>("/api/me");
  const t = accountWords(words, canWrite(me));
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const { connection, name } = person;

  async function end() {
    setBusy(true);
    setFailed(false);
    try {
      await api(`/api/people/${person.id}/connection`, { method: "DELETE" });
      onDone();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const stopped = person.may_have_stopped || (person.stopped && connection === "none");
  if (!me?.signed_in || person.is_practice || !person.is_adult || stopped) return null;
  if (invitesFirst(person, me)) return null; // it is at the top of the page
  return (
    <Fold title={t.together}>
      {connection === "on" ? (
        <>
          <p className="text-xl">{t.connected(name)}</p>
          <Confirm
            ask={t.end}
            warning={t.endWarning(name)}
            confirm={t.endYes}
            busy={busy}
            onConfirm={end}
          />
          {failed && (
            <p role="alert" className="text-xl text-danger">
              {words.didntSave}
            </p>
          )}
        </>
      ) : (
        <>
          <p className="text-xl">
            {connection === "ended" ? t.apart(name) : t.togetherAbout(name)}
          </p>
          <Invite person={person} me={me} />
        </>
      )}
    </Fold>
  );
}

function Invite({ person, me, first }: { person: Person; me: Me; first?: boolean }) {
  const words = useWords();
  const t = words.account;
  const [adult, setAdult] = useState(me.said_adult);
  const [link, setLink] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);

  async function make() {
    setBusy(true);
    setFailed(null);
    try {
      const { code } = await api<{ code: string }>(`/api/people/${person.id}/connect`, {
        method: "POST",
        json: { adult, timezone: ownZone(), texts: canWrite(me) },
      });
      // After the # so that it never reaches a server log.
      setLink(new URL(`/connect#${code}`, window.location.href).href);
    } catch (reason) {
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  if (link) {
    return (
      <div ref={goOnHere} tabIndex={-1} className="flex flex-col gap-4 outline-none">
        <SendLink
          message={messageToConnect(words.language, person.name, ANDROID_APP, canWrite(me))}
          language={words.language}
          link={link}
          note={t.inviteHint}
        />
      </div>
    );
  }
  return (
    <>
      {/* The invitation is also the user's own yes to texts, so this stands above its button. In the
          other place, `Connection` says it. */}
      {first && canWrite(me) && (
        <p className="text-xl">{words.texts.account.togetherAbout(person.name)}</p>
      )}
      <p className={hint}>
        {t.theySee(me.name)}{" "}
        <Link href="/voice" className={quiet}>
          {words.calendar.change}
        </Link>
      </p>
      <p className={hint}>{t.ifToAi}</p>
      {!me.said_adult && <Adult on={adult} onChange={setAdult} />}
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, words.welcome.failed, words)}
        </p>
      )}
      <button
        type="button"
        disabled={busy || !adult}
        className={first ? primary : secondary}
        onClick={make}
      >
        {busy ? words.oneMoment : person.invited ? t.again : first ? t.inviteShort : t.invite}
      </button>
    </>
  );
}

/** An account is for people of 18 and over, and only they can say so. */
export function Adult({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="flex min-h-12 cursor-pointer items-center gap-4 text-xl">
      <input
        type="checkbox"
        checked={on}
        onChange={(event) => onChange(event.target.checked)}
        className="size-6 shrink-0 accent-accent"
      />
      {useWords().account.adult}
    </label>
  );
}
