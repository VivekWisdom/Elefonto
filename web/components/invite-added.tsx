"use client";

import { useState } from "react";
import { Adult } from "@/app/(app)/people/[id]/connection";
import { SendLink } from "@/app/ring/send-link";
import { api, explain } from "@/lib/api";
import { whatsAppDigits } from "@/lib/contacts";
import { goOnHere } from "@/lib/focus";
import { type Added, type Invitation, makeInvitation, mayBeInvited } from "@/lib/invitation";
import { canWrite, type Me } from "@/lib/people";
import { inPhoneApp } from "@/lib/phone-app";
import { ownZone } from "@/lib/times";
import { heading, hint, primary } from "@/lib/ui";
import { Foot } from "./foot";
import { GoogleSignIn } from "./keep-space";
import { useWords } from "./screens";

type Props = {
  me: Me;
  people: Added[];
  onDone: () => void;
  /** On a page with the tabs below. */
  aboveTabs?: boolean;
};

/**
 * An invitation for each adult, which the user sends from WhatsApp, one press for each. Only
 * accepting it is a yes to calls. Nobody under 18 is ever offered one.
 */
export function InviteAdded({ me, people, onDone, aboveTabs }: Props) {
  const words = useWords();
  const t = words.contactFile;
  const [adult, setAdult] = useState(me.said_adult);
  const texts = canWrite(me);
  return (
    <section className="flex flex-1 flex-col gap-5">
      <h2 ref={goOnHere} tabIndex={-1} className={`${heading} outline-none`}>
        {words.account.sendTitle}
      </h2>
      {me.signed_in ? (
        <>
          {/* Each invitation is also the user's own yes to texts. */}
          {texts && <p className="text-xl">{words.texts.invites}</p>}
          <p className={hint}>{t.inviteHint}</p>
          <p className={hint}>{words.account.ifToAi}</p>
          {!me.said_adult && <Adult on={adult} onChange={setAdult} />}
          <ul className="flex flex-col divide-y divide-foreground/10">
            {mayBeInvited(people).map((one) => (
              <li key={one.person.id} className="flex flex-col gap-4 py-4">
                <InviteOne one={one} adult={adult} texts={texts} />
              </li>
            ))}
          </ul>
        </>
      ) : (
        <>
          <p className={hint}>{words.account.signIn}</p>
          <GoogleSignIn />
        </>
      )}
      <Foot aboveTabs={aboveTabs}>
        <button type="button" onClick={onDone} className={primary}>
          {words.next}
        </button>
      </Foot>
    </section>
  );
}

const small =
  "flex min-h-12 min-w-28 max-w-[55%] shrink-0 items-center justify-center rounded-full px-4 py-2 text-center text-lg font-semibold disabled:opacity-60 focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

function InviteOne({ one, adult, texts }: { one: Added; adult: boolean; texts: boolean }) {
  const words = useWords();
  const t = words.account;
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
        { adult, timezone: ownZone(), texts },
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

  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0 wrap-anywhere">
          <p className="text-xl font-semibold">{person.name}</p>
          <p role="status" className="text-lg font-semibold text-accent empty:hidden">
            {made && `✓ ${t.invited}`}
          </p>
        </div>
        {!made ? (
          <button
            type="button"
            disabled={busy || !adult}
            onClick={make}
            aria-label={name}
            className={`${small} border-2 border-accent text-accent`}
          >
            {busy ? words.oneMoment : t.inviteShort}
          </button>
        ) : (
          made.chat && (
            // The same invitation, if WhatsApp didn't open or was closed.
            <a
              ref={goOnHere}
              href={made.chat}
              target="_blank"
              rel="noreferrer"
              aria-label={`${t.again}: ${person.name}`}
              className={`${small} border-2 border-foreground/20`}
            >
              {t.again}
            </a>
          )
        )}
      </div>
      {made && !made.chat && (
        <div ref={goOnHere} tabIndex={-1} className="flex flex-col gap-4 outline-none">
          <SendLink
            message={made.message}
            language={words.language}
            link={made.link}
            note={t.inviteHint}
          />
        </div>
      )}
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, words.welcome.failed, words)}
        </p>
      )}
    </>
  );
}
