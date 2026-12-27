"use client";

import Link from "next/link";
import { useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import { NEW_GROUP, thisWeek, weekOfGroup } from "@/lib/circles";
import { card, heading, hint, secondary } from "@/lib/ui";
import { type Circle, kindName, type Plan } from "@/lib/week";

/** The family, friends and clubs that share calls out, each with its week. */
export function Groups() {
  const words = useWords();
  const { data: circles, failed } = useLoad<Circle[]>("/api/circles");
  return (
    <section className="flex flex-col gap-4">
      <h2 className={heading}>{words.circles.groups}</h2>
      {!circles && failed && <p className="text-xl text-danger">{words.loadFailed}</p>}
      {circles && circles.length > 0 && <GroupCards circles={circles} />}
      <Link href={NEW_GROUP} className={secondary}>
        {words.family.newCircle}
      </Link>
    </section>
  );
}

/** Each opens the group's own page. */
export function GroupCards({ circles }: { circles: Circle[] }) {
  return (
    <ul className="flex flex-col gap-3">
      {circles.map((circle) => (
        <li key={circle.id}>
          <Group circle={circle} />
        </li>
      ))}
    </ul>
  );
}

function Group({ circle }: { circle: Circle }) {
  const words = useWords();
  const { data, failed } = useLoad<{ in_use: Plan | null }>(`/api/circles/${circle.id}/plan`);
  const week = data && thisWeek(data.in_use, words);
  return (
    <Link
      href={weekOfGroup(circle.id)}
      className={`${card} flex flex-col gap-2 focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground`}
    >
      <span className="flex items-baseline justify-between gap-4">
        <span className="min-w-0 text-xl font-semibold wrap-anywhere">{circle.name}</span>
        <span className={`${hint} shrink-0`}>{kindName(circle.kind, words)}</span>
      </span>
      {failed && <span className="text-lg text-danger">{words.loadFailed}</span>}
      {typeof week === "string" ? (
        <span className={hint}>{week}</span>
      ) : (
        week?.map(({ key, day, text }) => (
          <span key={key} className="flex gap-3 text-lg">
            <span className="min-w-12 shrink-0 text-muted">{day}</span>
            <span className="min-w-0 wrap-anywhere">{text}</span>
          </span>
        ))
      )}
    </Link>
  );
}
