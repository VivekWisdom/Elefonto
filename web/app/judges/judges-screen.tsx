"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";
import { LogoMark } from "@/components/logo/logo-mark";
import { Wordmark } from "@/components/logo/wordmark";
import { Loading } from "@/components/loading";
import { useAsked, useMe } from "@/components/screens";
import { enter } from "@/components/try-it";
import { ApiError, api } from "@/lib/api";
import { rememberClosed } from "@/lib/closed-space";
import { forgetGreeting } from "@/lib/greeting";
import { askAgain } from "@/lib/tour";
import { card, field, hint, label, primary, title } from "@/lib/ui";
import { t } from "./texts";

export function JudgesScreen() {
  const me = useMe();
  const asked = useAsked();
  if (!asked) return <Loading />;
  return <SignIn other={Boolean(me) && !me?.is_judge} inside={Boolean(me?.is_judge)} />;
}

function why(reason: unknown) {
  if (!(reason instanceof ApiError)) return t.failed;
  if (reason.status === 403) return t.wrong;
  if (reason.status === 404) return t.closed;
  if (reason.status === 429) return reason.detail === "everyone_limit" ? t.full : t.often;
  return t.failed;
}

/** After it they go the way that everyone goes, beginning with the setup. */
function SignIn({ other, inside }: { other: boolean; inside: boolean }) {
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
      askAgain();
      forgetGreeting();
      enter("/");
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
      {inside ? (
        <div className={`${card} flex flex-col gap-5 lg:p-10`}>
          <p className="text-xl">{t.inside}</p>
          <Link href="/" className={primary}>
            {t.goOn}
          </Link>
        </div>
      ) : (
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
      )}
    </div>
  );
}
