"use client";

import { useCallback, useEffect, useState } from "react";
import { EndCall, MakeCall, SendTheLink, useOpenCall, WhoIsHere } from "@/components/family-call-panel";
import { useMe, useWords } from "@/components/screens";
import { api } from "@/lib/api";
import { type Hosting, keepHosting } from "@/lib/family/kept";
import type { Person } from "@/lib/people";
import { heading, hint, secondary } from "@/lib/ui";
import { type Circle, MOST_PEOPLE, peopleIn } from "@/lib/week";

type Props = {
  circle: Circle;
  people: Person[];
  /** Leads to who is in it, when they are too many for one call. */
  onEdit: () => void;
};

/** One call for everyone in the circle. Nobody is rung: the user sends the link. */
export function CircleCall(props: Props) {
  // Nothing speaks of these calls while there are none.
  return useMe()?.can_family_call ? <Call {...props} /> : null;
}

function Call({ circle, people, onEdit }: Props) {
  const words = useWords();
  const t = words.familyCall;
  const me = useMe();
  // Undefined until our server has said whether there is one, on whatever device it was made.
  const [call, setCall] = useState<Hosting | null | undefined>(undefined);
  const [making, setMaking] = useState(false);
  const [tooMany, setTooMany] = useState(false);
  const { id } = circle;
  const hasOne = Boolean(call);

  useEffect(() => {
    if (hasOne) return; // then it is looked after below
    let active = true;
    async function find() {
      if (document.visibilityState !== "visible") return;
      // If that fails, the button is there all the same: starting one gives the call that is open.
      const found = await api<Hosting | null>(`/api/family/circles/${id}`).catch(() => null);
      if (!active) return;
      const mine = found && { ...found, circle_id: id };
      if (mine) keepHosting(mine); // the page of the call knows its host by this
      setCall(mine);
    }
    void find();
    document.addEventListener("visibilitychange", find);
    return () => {
      active = false;
      document.removeEventListener("visibilitychange", find);
    };
  }, [id, hasOne]);

  const changed = useCallback((next: Hosting | null) => {
    setCall(next);
    setMaking(false);
  }, []);

  if (call === undefined) return null;
  if (call) return <Open key={call.id} call={call} onChange={changed} />;
  const isTooLarge = tooMany || peopleIn(circle, people).length > MOST_PEOPLE;
  return (
    <section className="flex flex-col gap-4">
      {!making ? (
        <>
          <button type="button" className={secondary} onClick={() => setMaking(true)}>
            {t.title}
          </button>
          <p className={hint}>{t.short}</p>
        </>
      ) : isTooLarge ? (
        <>
          <h2 className={heading}>{t.title}</h2>
          <p role="status" className="text-xl">
            {words.circles.tooMany}
          </p>
          <button type="button" className={secondary} onClick={onEdit}>
            {words.circles.editPeople}
          </button>
        </>
      ) : (
        <>
          <h2 className={heading}>{t.title}</h2>
          <p className="text-xl">{t.nobodyRung}</p>
          <MakeCall
            first={!me || me.language === "en" ? null : me.language}
            circle={id}
            onMade={changed}
            onTooMany={() => setTooMany(true)}
          />
        </>
      )}
    </section>
  );
}

function Open({ call, onChange }: { call: Hosting; onChange: (call: Hosting | null) => void }) {
  const t = useWords().familyCall;
  const { people, end } = useOpenCall(call, onChange);
  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{t.open}</h2>
      <WhoIsHere people={people} code={call.code} />
      <SendTheLink code={call.code} />
      <EndCall onEnd={end} />
    </section>
  );
}
