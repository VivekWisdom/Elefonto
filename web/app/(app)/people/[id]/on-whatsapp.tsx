"use client";

import { useState } from "react";
import { Fold } from "@/components/fold";
import { useWords } from "@/components/screens";
import { ApiError, api, limitReached, useLoad } from "@/lib/api";
import type { Person } from "@/lib/people";
import { whyNoPhone } from "@/lib/phones";
import { dayAndMonth } from "@/lib/times";
import { hint, secondary } from "@/lib/ui";

type OnIt = {
  on: boolean;
  state: "not_asked" | "asked" | "allowed" | "refused" | "over";
  asked_at: string | null;
  until: string | null;
  may_ask: boolean;
};

/** WhatsApp lets us ring somebody only after they allowed it there, and lets us ask only seldom. */
export function OnWhatsapp({ person }: { person: Person }) {
  const words = useWords();
  const t = words.phones.whatsapp;
  const path = `/api/people/${person.id}/whatsapp`;
  const { data, reload } = useLoad<OnIt>(path);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (!data?.on) return null;

  async function ask() {
    setBusy(true);
    setProblem(null);
    try {
      await api(`${path}/ask`, { method: "POST" });
    } catch (reason) {
      const detail = reason instanceof ApiError ? reason.detail : null;
      const known = detail === "asked_lately" ? t.wait : detail === "refused" ? t.refused : null;
      setProblem(
        known ?? limitReached(reason, words) ?? whyNoPhone(detail, person.name, words) ?? words.ring.didntGoThrough,
      );
    } finally {
      setBusy(false);
      reload();
    }
  }

  const day = (iso: string) => dayAndMonth(new Date(iso), words);
  const { state, asked_at, until, may_ask } = data;
  const said =
    state === "asked"
      ? asked_at && t.asked(day(asked_at))
      : state === "allowed"
        ? `${t.allowed}${until ? ` ${t.until(day(until))}` : ""}`
        : state === "refused"
          ? t.refused
          : state === "over"
            ? t.over
            : null;
  const asks = may_ask && state !== "refused" && state !== "allowed";
  const tooSoon = !may_ask && (state === "over" || state === "not_asked");
  return (
    <Fold title={t.title}>
      {said && (
        <p role="status" className="text-xl">
          {said}
        </p>
      )}
      {(state === "not_asked" || state === "over") && <p className="text-xl">{t.about}</p>}
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      {asks && (
        <>
          <p className={hint}>{t.next}</p>
          <button type="button" disabled={busy} className={secondary} onClick={ask}>
            {t.ask}
          </button>
        </>
      )}
      {tooSoon && !problem && <p className={hint}>{t.wait}</p>}
    </Fold>
  );
}
