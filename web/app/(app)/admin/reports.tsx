"use client";

import { useState } from "react";
import { LoadFailed } from "@/components/load-failed";
import { api, useLoad } from "@/lib/api";
import { hint } from "@/lib/ui";
import { Active } from "./accounts";
import { AskFirst, Said } from "./ask-first";
import { small } from "./features";
import { day, t, whose } from "./texts";

type Side = { id: number; name: string; email: string | null; deactivated: boolean };
type Report = {
  id: number;
  by: Side;
  about: Side;
  reason: keyof typeof t.reasons;
  at: string;
  done: boolean;
  /** Null: it wasn't sent along, or the report is closed. */
  text: string | null;
  /** It was sent along and can't be opened. */
  broken: boolean;
};
/** Not `ready`: before the database has the table. */
type Found = { ready: boolean; reports: Report[] };

const PATH = "/api/admin/reports";

/** Texts between two accounts that one of them reported, the open ones first. */
export function Reports({ onChange }: { onChange: () => void }) {
  const { data, failed, reload } = useLoad<Found>(PATH);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : null;
  if (!data.ready) return <p className={hint}>{t.reportsNotReady}</p>;
  function changed() {
    reload();
    onChange();
  }
  return (
    <>
      <p className={hint}>{t.aboutReports}</p>
      {!data.reports.length && <p className={hint}>{t.nobodyReported}</p>}
      <ul className="flex flex-col divide-y divide-foreground/10">
        {data.reports.map((one) => (
          <One key={one.id} report={one} onChange={changed} />
        ))}
      </ul>
    </>
  );
}

function One({ report, onChange }: { report: Report; onChange: () => void }) {
  const { id, by, about, reason, at, done, text, broken } = report;
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function change(path: string, json: object) {
    setBusy(true);
    setFailed(false);
    try {
      await api(path, { method: "PUT", json });
      onChange();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-2 py-4">
      <p className="text-xl font-semibold wrap-anywhere">
        {t.wroteIt(whose(about.name, about.email))}
      </p>
      <p className={`${hint} wrap-anywhere`}>
        {[t.reportedBy(whose(by.name, by.email)), t.reasons[reason], day(at), done && t.done]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {text !== null && (
        <p className="border-l-4 border-foreground/20 pl-4 text-lg whitespace-pre-wrap wrap-anywhere">
          {text}
        </p>
      )}
      {broken && <p className={hint}>{t.brokenText}</p>}
      {!done && !broken && text === null && <p className={hint}>{t.noText}</p>}
      <Active account={{ ...about, is_admin: false }} busy={busy} onChange={change} />
      {!done &&
        (asking ? (
          <AskFirst
            question={t.askClose}
            yes={t.closeReport}
            busy={busy}
            onYes={() => void change(`${PATH}/${id}`, { done: true }).then(() => setAsking(false))}
            onNo={() => setAsking(false)}
          >
            <p className={hint}>{t.closingDeletes}</p>
          </AskFirst>
        ) : (
          <button type="button" disabled={busy} onClick={() => setAsking(true)} className={`${small} self-start`}>
            {t.closeReport}
          </button>
        ))}
      <Said failed={failed ? t.failed : null} />
    </li>
  );
}
