"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import { WEEK, weekOfGroup } from "@/lib/circles";
import type { Person } from "@/lib/people";
import { hint, quiet, secondary, title } from "@/lib/ui";
import { type Circle, someoneIsSkipped } from "@/lib/week";
import { CircleForm } from "./circle-form";
import { CirclePlan } from "./circle-plan";

/** Who shares the calls out, and their week. The app contacts nobody in it. */
export function WeekScreen({ open }: { open: number | "new" | null }) {
  const words = useWords();
  const router = useRouter();
  const t = words.family;
  const { data: circles, failed, reload } = useLoad<Circle[]>("/api/circles");
  const { data: people, failed: noPeople, reload: again } = useLoad<Person[]>("/api/people");
  const [editing, setEditing] = useState<number | "new" | null>(open === "new" ? open : null);

  if (!circles || !people) {
    const error = failed ?? noPeople;
    if (!error) return <Loading />;
    return (
      <LoadFailed
        error={error}
        onRetry={() => {
          reload();
          again();
        }}
      />
    );
  }

  const adults = people.filter(
    (one) => one.is_adult && !one.is_practice && !one.stopped && !one.may_have_stopped && one.consent_at,
  );
  const edited = circles.find((one) => one.id === editing);
  const editor = edited || editing === "new" || !circles.length;
  const only = circles.filter((one) => one.id === open);
  const shown = only.length ? only : circles;

  /** The address says "new" until then, and loading it again would open an empty form. */
  function close(made?: number) {
    setEditing(null);
    if (open === "new") router.replace(made ? weekOfGroup(made) : WEEK);
  }

  return (
    <>
      <header className="flex flex-col gap-2">
        <Link href="/people" className={`${quiet} flex items-center self-start`}>
          {words.backToPeople}
        </Link>
        <h1 className={title}>{editor && !edited ? t.newCircle : t.weekTitle}</h1>
        {editor && <p className={hint}>{t.whoCounts}</p>}
      </header>
      {editor ? (
        <CircleForm
          key={editing}
          circle={edited}
          people={adults}
          onDone={(made) => {
            close(made);
            reload();
          }}
          onCancel={circles.length ? () => close() : undefined}
        />
      ) : (
        <>
          {shown.map((circle) => (
            <CirclePlan
              key={circle.id}
              circle={circle}
              people={adults}
              skips={someoneIsSkipped(circle, people)}
              onEdit={() => setEditing(circle.id)}
            />
          ))}
          {!only.length && (
            <button type="button" className={secondary} onClick={() => setEditing("new")}>
              {t.newCircle}
            </button>
          )}
        </>
      )}
    </>
  );
}
