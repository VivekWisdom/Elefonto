"use client";

import { useState } from "react";
import { AskFirst } from "@/components/ask-first";
import { Foot } from "@/components/foot";
import { FromContacts } from "@/components/from-contacts";
import { InviteAdded } from "@/components/invite-added";
import { useWords } from "@/components/screens";
import { api, explain, useLoad } from "@/lib/api";
import { canInvite } from "@/lib/invitation";
import { type Person, relationName } from "@/lib/people";
import { hint, primary, quiet, secondary, title } from "@/lib/ui";
import { PersonForm } from "../(app)/people/person-form";
import type { StepProps } from "./setup-screen";

export function People({ me, reload: reloadMe, next }: StepProps) {
  const words = useWords();
  const t = words.setupPeople;
  const { data: people, reload } = useLoad<Person[]>("/api/people");
  const [adding, setAdding] = useState(false);
  const [asking, setAsking] = useState<number | null>(null);
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const real = people?.filter((one) => !one.is_practice && !one.is_sample) ?? [];
  const samples = people?.filter((one) => one.is_sample) ?? []; // only in a judge's space
  const ask = real.find((one) => one.id === asking);
  /** Adults say yes themselves, by accepting. The rest have to be asked by the user. */
  const invites = (one: Person) => one.is_adult && canInvite(me);

  function standing(one: Person) {
    const asked = one.consent_at ? t.saidYes : one.invited ? words.account.invited : t.notAsked;
    return one.relation ? t.standing(relationName(one.relation, words), asked) : asked;
  }

  async function add(values: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      const made = await api<Person>("/api/people", { method: "POST", json: values });
      setAdding(false);
      setAsking(made.id);
      reload();
    } catch (reason) {
      setError(explain(reason, words.nameDidntSave, words));
    } finally {
      setBusy(false);
    }
  }

  if (ask && invites(ask)) {
    return (
      <InviteAdded
        me={me}
        people={[{ person: ask, phone: "" }]}
        onDone={() => {
          setAsking(null);
          reload();
          reloadMe(); // they aren't asked twice whether they are 18
        }}
      />
    );
  }
  if (ask) {
    return (
      <div className="flex flex-1 flex-col gap-5">
        <h1 className={title}>{t.askFirst(ask.name)}</h1>
        <AskFirst
          key={`${ask.language} ${ask.is_adult}`}
          person={ask}
          onDone={() => {
            setAsking(null);
            reload();
          }}
        />
        <button type="button" onClick={() => setAsking(null)} className={quiet}>
          {t.askLater}
        </button>
      </div>
    );
  }
  if (adding) {
    return (
      <div className="flex flex-1 flex-col gap-6">
        <h1 className={title}>{words.addSomeone}</h1>
        <PersonForm short busy={busy} submit={words.addThem} onSubmit={add} />
        {error && (
          <p role="alert" className="text-xl text-danger">
            {error}
          </p>
        )}
        <button type="button" onClick={() => setAdding(false)} className={quiet}>
          {words.cancel}
        </button>
      </div>
    );
  }
  // One thing at a time: while the user picks or invites, the rest is out of the way.
  return (
    <>
      <div className="flex flex-1 flex-col gap-6">
        {!picking && (
          <>
            {/* In Telugu one word of it is wider than a small phone. */}
            <h1 className={`${title} wrap-anywhere`}>{t.title}</h1>
            {real.length ? (
              <ul className="flex flex-col divide-y divide-foreground/10">
                {real.map((one) => (
                  <li key={one.id} className="flex flex-wrap items-center justify-between gap-4 py-4">
                    <div>
                      <p className="text-2xl font-semibold">{one.name}</p>
                      <p className={hint}>
                        {standing(one)}
                      </p>
                    </div>
                    {!one.consent_at && (
                      <button type="button" onClick={() => setAsking(one.id)} className={quiet}>
                        {!invites(one)
                          ? words.today.noteTheirYes
                          : one.invited
                            ? words.account.again
                            : words.account.inviteShort}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xl">{t.start}</p>
            )}
            {samples.length > 0 && (
              <section className="flex flex-col gap-3 rounded-2xl border-2 border-foreground/20 px-5 py-4">
                <p className="text-xl">{t.samples}</p>
                <ul className="flex flex-wrap gap-2">
                  {samples.map((one) => (
                    <li key={one.id} className="rounded-full bg-foreground/5 px-4 py-1 text-lg">
                      {one.name}
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <button
              type="button"
              onClick={() => setAdding(true)}
              className={real.length || samples.length ? secondary : primary}
            >
              {real.length ? t.addElse : words.addSomeone}
            </button>
          </>
        )}
        <FromContacts onAdded={reload} onOpen={setPicking} />
      </div>
      {real.length + samples.length > 0 && !picking && (
        <Foot>
          <button type="button" onClick={next} className={primary}>
            {words.next}
          </button>
        </Foot>
      )}
    </>
  );
}
