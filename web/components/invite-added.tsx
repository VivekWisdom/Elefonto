"use client";

import { useState } from "react";
import { Adult } from "@/app/(app)/people/[id]/connection";
import { SendLink } from "@/app/ring/send-link";
import { api, explain } from "@/lib/api";
import { whatsAppDigits } from "@/lib/contacts";
import { goOnHere } from "@/lib/focus";
import { type Added, type Invitation, makeInvitation, mayBeInvited } from "@/lib/invitation";
import type { Me } from "@/lib/people";
import { inPhoneApp } from "@/lib/phone-app";
import { ownZone } from "@/lib/times";
import { heading, hint, primary, secondary } from "@/lib/ui";
import { GoogleSignIn } from "./keep-space";
import { useWords } from "./screens";

type Props = {
  me: Me;
  people: Added[];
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
  return (
    <section className="flex flex-col gap-5">
      <h2 ref={goOnHere} tabIndex={-1} className={`${heading} outline-none`}>
        {words.account.together}
      </h2>
      {me.signed_in ? (
        <>
          <p className={hint}>{t.inviteHint}</p>
          <Adult on={adult} onChange={setAdult} />
          <ul className="flex flex-col gap-4">
            {mayBeInvited(people).map((one) => (
              <li key={one.person.id} className="flex flex-col gap-4">
                <InviteOne one={one} adult={adult} />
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

function InviteOne({ one, adult }: { one: Added; adult: boolean }) {
  const words = useWords();
  const { person, phone } = one;
  const name = words.contactFile.invite(person.name);
  const [made, setMade] = useState<Invitation | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);

  async function make() {
    setBusy(true);
    setFailed(null);
    // Browsers open a new page only at once after a press, and the link takes a moment to make. The
    // phone app opens WhatsApp itself, from any address outside our site.
    const opens = whatsAppDigits(phone, person.timezone) !== null;
    const tab = opens && !inPhoneApp() ? window.open("", "_blank") : null;
    if (tab) tab.opener = null;
    try {
      const { chat, ...rest } = await makeInvitation(
        one,
        { adult, timezone: ownZone() },
        (path, json) => api(path, { method: "POST", json }),
        window.location.href,
        words.language,
      );
      setMade({ chat, ...rest });
      if (!chat) return;
      if (tab) tab.location.replace(chat);
      else if (inPhoneApp()) window.location.assign(chat);
    } catch (reason) {
      tab?.close();
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  if (made?.chat) {
    return (
      // The same invitation again, if WhatsApp didn't open or was closed.
      <a
        ref={goOnHere}
        href={made.chat}
        target="_blank"
        rel="noreferrer"
        className={secondary}
      >
        {name}
      </a>
    );
  }
  if (made) {
    return (
      <div ref={goOnHere} tabIndex={-1} className="flex flex-col gap-4 outline-none">
        <SendLink
          message={made.message}
          language={words.language}
          link={made.link}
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
