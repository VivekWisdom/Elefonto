"use client";

import { useState } from "react";
import { Adult } from "@/app/(app)/people/[id]/connection";
import { SendLink } from "@/app/ring/send-link";
import { api, explain } from "@/lib/api";
import { whatsAppDigits, whatsAppLink } from "@/lib/contacts";
import type { Me, Person } from "@/lib/people";
import { inPhoneApp } from "@/lib/phone-app";
import { ownZone } from "@/lib/times";
import { messageToConnect } from "@/lib/to-them";
import { heading, hint, primary, secondary } from "@/lib/ui";
import { GoogleSignIn } from "./keep-space";
import { useWords } from "./screens";

/** What was pressed is gone, so whoever uses a keyboard or a screen reader goes on here. */
const goOn = (element: HTMLElement | null) => element?.focus();

type Props = {
  me: Me;
  /** `phone` is from the user's contacts. It goes into a WhatsApp link, and never to our server. */
  people: { person: Person; phone: string }[];
  onDone: () => void;
};

/**
 * Right after adding people: an invitation for each adult, which the user sends from WhatsApp. Only
 * accepting it is a yes to calls. Nobody under 18 is ever offered one.
 */
export function InviteAdded({ me, people, onDone }: Props) {
  const words = useWords();
  const t = words.contactFile;
  const [adult, setAdult] = useState(false);
  const adults = people.filter(({ person }) => person.is_adult && !person.is_practice);
  return (
    <section className="flex flex-col gap-5">
      <h2 ref={goOn} tabIndex={-1} className={`${heading} outline-none`}>
        {words.account.together}
      </h2>
      {me.signed_in ? (
        <>
          <p className={hint}>{t.inviteHint}</p>
          <Adult on={adult} onChange={setAdult} />
          <ul className="flex flex-col gap-4">
            {adults.map(({ person, phone }) => (
              <li key={person.id} className="flex flex-col gap-4">
                <InviteOne person={person} phone={phone} adult={adult} />
              </li>
            ))}
          </ul>
          <p className={hint}>{words.account.theySee(me.name)}</p>
        </>
      ) : (
        <>
          <p className={hint}>{words.account.signIn}</p>
          <GoogleSignIn />
        </>
      )}
      <button type="button" onClick={onDone} className={primary}>
        {words.next}
      </button>
    </section>
  );
}

function InviteOne({ person, phone, adult }: { person: Person; phone: string; adult: boolean }) {
  const words = useWords();
  const name = words.contactFile.invite(person.name);
  const [link, setLink] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  const digits = whatsAppDigits(phone, person.timezone);
  const message = messageToConnect(person.language, person.name);

  async function make() {
    setBusy(true);
    setFailed(null);
    // Browsers open a new page only at once after a press, and the link takes a moment to make. The
    // phone app opens WhatsApp itself, from any address outside our site.
    const tab = digits && !inPhoneApp() ? window.open("", "_blank") : null;
    if (tab) tab.opener = null;
    try {
      const { code } = await api<{ code: string }>(`/api/people/${person.id}/connect`, {
        method: "POST",
        json: { adult, timezone: ownZone() },
      });
      // After the # so that it never reaches a server log.
      const made = new URL(`/connect#${code}`, window.location.href).href;
      setLink(made);
      if (!digits) return;
      const chat = whatsAppLink(digits, `${message}\n${made}`);
      if (tab) tab.location.replace(chat);
      else if (inPhoneApp()) window.location.assign(chat);
    } catch (reason) {
      tab?.close();
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  if (link && digits) {
    return (
      // The same invitation again, if WhatsApp didn't open or was closed.
      <a
        ref={goOn}
        href={whatsAppLink(digits, `${message}\n${link}`)}
        target="_blank"
        rel="noreferrer"
        className={secondary}
      >
        {name}
      </a>
    );
  }
  if (link) {
    return (
      <div ref={goOn} tabIndex={-1} className="flex flex-col gap-4 outline-none">
        <SendLink
          message={message}
          language={person.language}
          link={link}
          note={words.account.inviteHint}
        />
      </div>
    );
  }
  return (
    <>
      <button type="button" disabled={busy || !adult} onClick={make} className={secondary}>
        {busy ? words.oneMoment : name}
      </button>
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, words.welcome.failed, words)}
        </p>
      )}
    </>
  );
}
