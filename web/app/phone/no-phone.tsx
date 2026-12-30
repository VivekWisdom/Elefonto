"use client";

import Link from "next/link";
import { TheirNumber } from "@/app/(app)/people/[id]/their-number";
import { Named, Side } from "@/components/alone";
import { AskFirst } from "@/components/ask-first";
import { Back } from "@/components/back";
import { useWords } from "@/components/screens";
import type { Person } from "@/lib/people";
import { missing, whyNoPhone } from "@/lib/phones";
import { primary, secondary, title } from "@/lib/ui";

type Props = {
  person: Person;
  reason: string | null;
  /** They saved what was missing, so the ways to their phone have to be asked for again. */
  onChange: () => void;
};

/** No phone can ring: why, and what can be done about it here. Never a dead end. */
export function NoPhone({ person, reason, onChange }: Props) {
  const words = useWords();
  const t = words.phones;
  const lacks = missing(reason);
  // Whoever said no, or hasn't said yes, gets no link either.
  const canSend = !person.cannot_ring && lacks !== "on their page";
  return (
    <>
      <Named />
      <div className="flex flex-1 flex-col justify-center gap-4">
        <h1 className={`${title} wrap-anywhere`}>
          {lacks === "number" || lacks === "yes" ? words.ring.call(person.name) : words.ring.cannotCall(person.name)}
        </h1>
        <p role="status" className="text-xl">
          {whyNoPhone(reason, person.name, words) ?? t.why.nothing}
        </p>
      </div>
      <Side>
        <div className="flex flex-col gap-4 text-left">
          {lacks === "number" && <TheirNumber person={person} again onDone={onChange} />}
          {(lacks === "yes" || lacks === "still yes") && (
            <AskFirst
              key={reason}
              person={person}
              // Without any yes they are asked about all calls. Then the message speaks of links as well.
              forPhone={reason !== "no_consent"}
              again={lacks === "still yes"}
              onDone={onChange}
            />
          )}
          {lacks === "on their page" && (
            <Link href={`/people/${person.id}`} className={primary}>
              {words.setupReady.see(person.name)}
            </Link>
          )}
          {reason === "no_minutes" && (
            <Link href="/settings" className={primary}>
              {t.toSettings}
            </Link>
          )}
          {canSend && (
            <Link href={`/ring?person=${person.id}&link=1`} className={lacks || reason === "no_minutes" ? secondary : primary}>
              {words.account.linkInstead}
            </Link>
          )}
          <Back to="/" center>
            {words.ring.backToToday}
          </Back>
        </div>
      </Side>
    </>
  );
}
