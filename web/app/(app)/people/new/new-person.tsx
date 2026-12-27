"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Back } from "@/components/back";
import { FromContacts } from "@/components/from-contacts";
import { useWords } from "@/components/screens";
import { api, explain } from "@/lib/api";
import type { Person } from "@/lib/people";
import { title } from "@/lib/ui";
import { PersonForm } from "../person-form";

export function NewPerson() {
  const router = useRouter();
  const t = useWords();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  /** People from the contacts are saved, and can be invited now. */
  const [added, setAdded] = useState(false);

  async function add(values: Record<string, unknown>) {
    setBusy(true);
    setFailed(null);
    try {
      const made = await api<Person>("/api/people", { method: "POST", json: values });
      router.push(`/people/${made.id}`);
    } catch (error) {
      setFailed(error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <header className="flex flex-col gap-3">
        <Back to="/people">{t.backToPeople}</Back>
        <h1 className={title}>{t.addSomeone}</h1>
      </header>
      <FromContacts
        onAdded={() => setAdded(true)}
        onDone={(people) =>
          router.push(people.length === 1 ? `/people/${people[0].id}` : "/people")
        }
      />
      {!added && <PersonForm busy={busy} submit={t.addThem} onSubmit={add} />}
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, t.nameDidntSave, t)}
        </p>
      )}
    </>
  );
}
