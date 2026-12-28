"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Back } from "@/components/back";
import { above, Column, Columns, sheet } from "@/components/columns";
import { FromContacts } from "@/components/from-contacts";
import { InviteAdded } from "@/components/invite-added";
import { useWords } from "@/components/screens";
import { api, explain, useLoad } from "@/lib/api";
import { canInvite } from "@/lib/invitation";
import type { Me, Person } from "@/lib/people";
import { title } from "@/lib/ui";
import { PersonForm } from "../person-form";

export function NewPerson() {
  const router = useRouter();
  const t = useWords();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  const { data: me } = useLoad<Me>("/api/me");
  /** The user is picking people from the contacts, or inviting them. */
  const [picking, setPicking] = useState(false);
  /** Someone added with the form, who can be invited now. */
  const [made, setMade] = useState<Person | null>(null);

  async function add(values: Record<string, unknown>) {
    setBusy(true);
    setFailed(null);
    try {
      const added = await api<Person>("/api/people", { method: "POST", json: values });
      // Accepting is the consent. Someone under 18 can't: their page says how to ask.
      if (added.is_adult && me && canInvite(me)) setMade(added);
      else router.push(`/people/${added.id}`);
    } catch (error) {
      setFailed(error);
    } finally {
      setBusy(false);
    }
  }

  if (made && me) {
    return (
      <InviteAdded
        aboveTabs
        me={me}
        people={[{ person: made, phone: "" }]}
        onDone={() => router.push(`/people/${made.id}`)}
      />
    );
  }
  return (
    <Columns className="wide:gap-y-6">
      {!picking && (
        <header className={`flex flex-col gap-3 ${above}`}>
          <Back to="/people">{t.backToPeople}</Back>
          <h1 className={title}>{t.addSomeone}</h1>
        </header>
      )}
      {/* First on a phone. The list of contacts then takes the whole width. */}
      <Column className={picking ? `${above} ${sheet}` : "wide:order-last"}>
        <FromContacts
          aboveTabs
          onOpen={setPicking}
          onDone={(people) =>
            router.push(people.length === 1 ? `/people/${people[0].id}` : "/people")
          }
        />
      </Column>
      {!picking && (
        <Column className={sheet}>
          <PersonForm pairs busy={busy} submit={t.addThem} onSubmit={add} />
        </Column>
      )}
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, t.nameDidntSave, t)}
        </p>
      )}
    </Columns>
  );
}
