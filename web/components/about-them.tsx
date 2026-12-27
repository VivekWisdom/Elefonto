"use client";

import { useState } from "react";
import { zoneText } from "@/app/(app)/people/person-form";
import { api, explain } from "@/lib/api";
import { AGE_GROUPS, type Person, RELATIONS, relationName } from "@/lib/people";
import { INDIA, ownZone, zoneName } from "@/lib/times";
import { primary } from "@/lib/ui";
import { Choice } from "./choice";
import { useWords } from "./screens";

/**
 * What nobody was asked when this person was only added to be invited. A call by link needs all
 * three: how the AI talks with them, whether it may chat, and at which hours it may ring.
 */
export function AboutThem({ person, onDone }: { person: Person; onDone: () => void }) {
  const words = useWords();
  const t = words.personForm;
  const [about, setAbout] = useState({ relation: "", age_group: "", timezone: "" });
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  const mine = ownZone();
  const zones = [...new Set([mine, INDIA, ...Intl.supportedValuesOf("timeZone").map(zoneName)])];

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFailed(null);
    try {
      await api(`/api/people/${person.id}`, { method: "PATCH", json: about });
      onDone();
    } catch (reason) {
      setFailed(reason);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-4">
      <Choice
        name={t.relation}
        value={about.relation}
        onChange={(relation) => setAbout({ ...about, relation })}
      >
        {RELATIONS.map((one) => (
          <option key={one} value={one}>
            {relationName(one, words)}
          </option>
        ))}
      </Choice>
      <Choice
        name={t.age}
        value={about.age_group}
        onChange={(age_group) => setAbout({ ...about, age_group })}
      >
        {AGE_GROUPS.map((group) => (
          <option key={group} value={group}>
            {t.ages[group]}
          </option>
        ))}
      </Choice>
      <Choice
        name={t.zone}
        value={about.timezone}
        onChange={(timezone) => setAbout({ ...about, timezone })}
      >
        {zones.map((one) => (
          <option key={one} value={one}>
            {one === mine || one === INDIA ? zoneText(one, mine, t) : one.replaceAll("_", " ")}
          </option>
        ))}
      </Choice>
      {failed !== null && (
        <p role="alert" className="text-xl text-danger">
          {explain(failed, words.didntSave, words)}
        </p>
      )}
      <button type="submit" disabled={busy} className={primary}>
        {words.next}
      </button>
    </form>
  );
}
