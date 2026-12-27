"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Person } from "@/lib/people";
import { dayAndMonth } from "@/lib/times";
import { field, label, secondary } from "@/lib/ui";
import { Fold } from "./fold";
import { useWords } from "./screens";
import { type Chat, Lines } from "./what-was-said";

type Found = Chat & { call_id: string; made_at: string };

/** Looks through all chats that were written down with one person. */
export function SearchWords({ person }: { person: Person }) {
  const words = useWords();
  const t = words.kept;
  const [text, setText] = useState("");
  const [found, setFound] = useState<Found[] | null>(null);
  const [state, setState] = useState<"" | "busy" | "failed">("");

  async function search(event: React.FormEvent) {
    event.preventDefault();
    setState("busy");
    try {
      const path = `/api/people/${person.id}/words/search`;
      setFound(await api<Found[]>(path, { method: "POST", json: { text: text.trim() } }));
      setState("");
    } catch {
      setState("failed");
    }
  }

  return (
    <Fold title={t.search}>
      <form onSubmit={search} role="search" className="flex flex-col gap-3">
        <input
          type="search"
          aria-label={t.search}
          required
          minLength={2}
          maxLength={80}
          value={text}
          onChange={(event) => setText(event.target.value)}
          className={field}
        />
        <button
          type="submit"
          disabled={state === "busy" || text.trim().length < 2}
          className={secondary}
        >
          {t.find}
        </button>
      </form>
      {state === "failed" && (
        <p role="alert" className="text-xl text-danger">
          {words.loadFailed}
        </p>
      )}
      <p role="status" className="text-xl empty:hidden">
        {found?.length === 0 && t.nothing}
      </p>
      {found?.map((one) => (
        <section key={one.call_id} className="flex flex-col gap-1">
          <h3 className={label}>{dayAndMonth(new Date(one.made_at), words)}</h3>
          <Lines chat={one} person={person.name} />
        </section>
      ))}
    </Fold>
  );
}
