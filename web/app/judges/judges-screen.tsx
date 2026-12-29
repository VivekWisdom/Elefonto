"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";
import { LogoMark } from "@/components/logo/logo-mark";
import { Wordmark } from "@/components/logo/wordmark";
import { Loading } from "@/components/loading";
import { useAsked, useMe } from "@/components/screens";
import { enter } from "@/components/try-it";
import { ApiError, api, useLoad } from "@/lib/api";
import { weekOfGroup } from "@/lib/circles";
import { rememberClosed } from "@/lib/closed-space";
import type { Person } from "@/lib/people";
import type { Circle } from "@/lib/week";
import { card, field, heading, hint, label, primary, secondary, title } from "@/lib/ui";
import { JUDGES } from "./link";
import { t } from "./texts";

export function JudgesScreen() {
  const me = useMe();
  const asked = useAsked();
  if (!asked) return <Loading />;
  return me?.is_judge ? <Route /> : <SignIn other={Boolean(me)} />;
}

function why(reason: unknown) {
  if (!(reason instanceof ApiError)) return t.failed;
  if (reason.status === 403) return t.wrong;
  if (reason.status === 404) return t.closed;
  if (reason.status === 429) return reason.detail === "everyone_limit" ? t.full : t.often;
  return t.failed;
}

function SignIn({ other }: { other: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function open(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const { again_until } = await api<{ again_until: string | null }>("/api/judges", {
        method: "POST",
        json: { name: String(typed.get("name")), password: String(typed.get("password")) },
      });
      if (again_until) rememberClosed(again_until);
      enter(JUDGES);
    } catch (reason) {
      setError(why(reason));
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-1 flex-col gap-8 lg:grid lg:grid-cols-2 lg:items-center lg:gap-16">
      <div className="flex flex-col gap-4">
        <Wordmark className="h-12 self-start" />
        <LogoMark state="calm" moves={false} className="hidden size-32 rounded-4xl lg:my-6 lg:block" />
        <h1 className={title}>{t.title}</h1>
        <p className="text-xl">{t.intro}</p>
        <p className={hint}>{t.again}</p>
      </div>
      <form onSubmit={open} className={`${card} flex flex-col gap-5 lg:p-10`}>
        <label className="flex flex-col gap-2">
          <span className={label}>{t.name}</span>
          <input name="name" required maxLength={100} autoComplete="username" autoCapitalize="none" spellCheck={false} className={field} />
        </label>
        <label className="flex flex-col gap-2">
          <span className={label}>{t.password}</span>
          <input name="password" type="password" required maxLength={200} autoComplete="current-password" className={field} />
        </label>
        {other && <p className={hint}>{t.other}</p>}
        {error && (
          <p role="alert" className="text-xl text-danger">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy} aria-busy={busy} className={primary}>
          {busy ? t.opening : t.open}
        </button>
      </form>
    </div>
  );
}

function Route() {
  const { data: people } = useLoad<Person[]>("/api/people");
  const { data: circles } = useLoad<Circle[]>("/api/circles");
  const practice = people?.find((one) => one.is_practice);
  const family = circles?.find((one) => one.kind === "family");
  if (!practice) return <Loading />;
  const where = (to: string) =>
    to === "recap" ? `/people/${practice.id}` : to === "week" ? (family ? weekOfGroup(family.id) : "/people") : to;
  return (
    <>
      <div className="flex flex-col gap-4">
        <Wordmark className="h-12 self-start" />
        <h1 className={title}>{t.routeTitle}</h1>
        <p className="text-xl">{t.madeUp(practice.name)}</p>
      </div>
      <ol className="flex flex-col gap-4">
        {t.steps(practice.name).map((step, at) => (
          <li key={step.title} className={`${card} flex flex-col gap-4 lg:grid lg:grid-cols-[3rem_1fr_18rem] lg:items-center lg:gap-6 lg:p-7`}>
            <span aria-hidden className="hidden text-4xl font-semibold text-accent lg:block">
              {at + 1}
            </span>
            <div className="flex flex-col gap-2">
              <h2 className={heading}>
                <span className="lg:sr-only">{at + 1}. </span>
                {step.title}
              </h2>
              <p className="text-xl">{step.text}</p>
            </div>
            <Link href={where(step.to)} className={secondary}>
              {step.go}
            </Link>
          </li>
        ))}
      </ol>
      <section className="flex flex-col gap-4">
        <h2 className={heading}>{t.more}</h2>
        <p className="text-xl">{t.moreText}</p>
        <div className="flex flex-col gap-3 lg:grid lg:grid-cols-2">
          <Link href="/" className={primary}>
            {t.today}
          </Link>
          <Link href="/open" className={secondary}>
            {t.openPage}
          </Link>
        </div>
        <p className={hint}>{t.close}</p>
      </section>
    </>
  );
}
