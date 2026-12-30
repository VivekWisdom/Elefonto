"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Back } from "@/components/back";
import { above, Column, Columns, sheet } from "@/components/columns";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import { WEEK, weekOfGroup } from "@/lib/circles";
import { inOrder } from "@/lib/order";
import type { Person } from "@/lib/people";
import { heading, hint, primary, secondary, title } from "@/lib/ui";
import { type Circle, kindName, mayBeInOne, peopleIn, someoneIsSkipped } from "@/lib/week";
import { GroupCards } from "../../people/groups";
import { CircleCall } from "./circle-call";
import { CircleForm } from "./circle-form";
import { CirclePlan } from "./circle-plan";
import { MembersLine } from "./members-line";

type Editing = "new" | "people" | "rest" | null;

/** One group: who is in it, and who calls whom this week. The app contacts nobody in it. */
export function WeekScreen({ open }: { open: number | "new" | null }) {
  const words = useWords();
  const router = useRouter();
  const t = words.family;
  const { data: circles, failed, reload } = useLoad<Circle[]>("/api/circles");
  const { data: people, failed: noPeople, reload: again } = useLoad<Person[]>("/api/people");
  const [editing, setEditing] = useState<Editing>(open === "new" ? open : null);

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

  const mine = inOrder(people.filter(mayBeInOne));
  const circle =
    circles.find((one) => one.id === open) ?? (circles.length === 1 ? circles[0] : undefined);
  const part = editing === "new" || !circle ? undefined : (editing ?? undefined);
  const isNew = editing === "new" || !circles.length;

  /** The address says "new" until then, and loading it again would open an empty form. */
  function close(made?: number) {
    setEditing(null);
    if (open === "new") router.replace(made ? weekOfGroup(made) : WEEK);
  }

  const page = isNew
    ? { name: t.newCircle, about: null }
    : part
      ? { name: part === "people" ? words.circles.editPeople : t.editCircle, about: circle?.name }
      : { name: circle?.name ?? t.weekTitle, about: circle && kindName(circle.kind, words) };
  return (
    <Columns className="wide:gap-y-6">
      <header className={`flex flex-col gap-2 ${above}`}>
        <Back to="/people">{words.backToPeople}</Back>
        <h1 className={`${title} wrap-anywhere`}>{page.name}</h1>
        {page.about && <p className={`${hint} wrap-anywhere`}>{page.about}</p>}
        {!isNew && !part && circle?.about && (
          <p className="text-xl wrap-anywhere">{circle.about}</p>
        )}
      </header>
      {isNew && !mine.length ? (
        <Column>
          <p className="text-xl">{words.circles.nobody}</p>
          <Link href="/people/new" className={primary}>
            {words.addSomeone}
          </Link>
        </Column>
      ) : isNew || part ? (
        <CircleForm
          key={part ?? "new"}
          circle={isNew ? undefined : circle}
          part={part}
          people={mine}
          onDone={(made) => {
            close(made);
            reload();
          }}
          onCancel={circles.length ? () => close() : undefined}
        />
      ) : circle ? (
        <>
          <Column className="wide:order-last">
            <section className={`contents wide:flex wide:flex-col wide:gap-4 ${sheet}`}>
              <h2 className={`${heading} hidden wide:block`}>{words.circles.whoFamily}</h2>
              <MembersLine people={peopleIn(circle, mine)} onEdit={() => setEditing("people")} />
            </section>
            <CircleCall key={circle.id} circle={circle} people={mine} onEdit={() => setEditing("people")} />
            <button
              type="button"
              className={`${secondary} hidden! wide:flex!`}
              onClick={() => setEditing("rest")}
            >
              {t.editCircle}
            </button>
          </Column>
          <Column>
            <CirclePlan
              key={circle.id}
              circle={circle}
              people={mine}
              skips={someoneIsSkipped(circle, mine)}
              onEdit={() => setEditing("rest")}
            />
          </Column>
        </>
      ) : (
        <>
          <Column>
            <GroupCards circles={circles} />
          </Column>
          <Column>
            <button type="button" className={secondary} onClick={() => setEditing("new")}>
              {t.newCircle}
            </button>
          </Column>
        </>
      )}
    </Columns>
  );
}
