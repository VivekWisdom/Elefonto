"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { api, limitReached, useLoad } from "@/lib/api";
import {
  count,
  hasArrived,
  type MoneyLine,
  noteBefore,
  payPage,
  type PhoneMoney,
  rupees,
} from "@/lib/phones";
import { dayAndMonth } from "@/lib/times";
import { heading, hint, secondary } from "@/lib/ui";
import { Fold } from "./fold";
import { useWords } from "./screens";

const LOOK_MS = 3_000;
const LOOKS = 40; // two minutes. After that it is read again when they come back to the page

const never = () => () => {};
const cameFromPaying = () => new URLSearchParams(window.location.search).get("bought") === "1";

/** The minutes for calls to ordinary phones: what is left, what can be bought, and what came of it. */
export function PhoneMinutes() {
  const words = useWords();
  const t = words.phones.money;
  const { locale } = words;
  const { data: money, reload } = useLoad<PhoneMoney>("/api/phone-money");
  const paid = useSyncExternalStore(never, cameFromPaying, () => false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const arrived = paid && money !== null && hasArrived(money.lines);
  const waits = paid && !arrived;

  // The money counts only once Razorpay has told our server, which can be after they are back here.
  useEffect(() => {
    if (!waits) return;
    let left = LOOKS;
    const timer = setInterval(() => {
      if (left-- > 0) reload();
      else clearInterval(timer);
    }, LOOK_MS);
    window.addEventListener("focus", reload);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", reload);
    };
  }, [waits, reload]);

  if (!money?.on) return null;

  async function buy(plan: string) {
    setBusy(true);
    setProblem(null);
    try {
      const { url } = await api<{ url: string }>("/api/phone-money/buy", { method: "POST", json: { plan } });
      const page = payPage(url);
      if (!page) throw new Error("no page to pay on");
      noteBefore(money?.lines ?? []);
      window.location.assign(page);
    } catch (reason) {
      setProblem(limitReached(reason, words) ?? t.cannotPay);
      setBusy(false); // otherwise they are on their way
    }
  }

  const day = (iso: string) => dayAndMonth(new Date(iso), words);
  function what({ kind, name }: MoneyLine) {
    if (kind === "used") return name ? t.usedWith(name) : t.used;
    return t[kind];
  }

  return (
    <section id="minutes" className="flex flex-col gap-4">
      <h2 className={heading}>{t.title}</h2>
      {paid && (
        <p role="status" className="text-xl font-semibold">
          {arrived ? t.arrived : t.waiting}
        </p>
      )}
      <div>
        <p className="text-xl font-semibold">{words.phones.minutesLeft(count(money.minutes_left, locale))}</p>
        {money.plan && <p className={hint}>{t.until(day(money.plan.until))}</p>}
      </div>
      {money.can_pay && money.plans.length > 0 && (
        <div className="flex flex-col gap-3">
          <h3 className="text-xl font-semibold">{t.buy}</h3>
          {money.plans.map((plan) => (
            <button
              key={plan.key}
              type="button"
              disabled={busy}
              className={secondary}
              onClick={() => buy(plan.key)}
            >
              {t.plan(count(plan.minutes, locale), rupees(plan.price_paise, locale), count(plan.days, locale))}
            </button>
          ))}
          <p className={hint}>{t.pay}</p>
        </div>
      )}
      {!money.can_pay && <p className={hint}>{t.cannotPay}</p>}
      {problem && (
        <p role="alert" className="text-xl text-danger">
          {problem}
        </p>
      )}
      {money.lines.length > 0 && (
        <Fold title={t.lines}>
          <ul className="flex flex-col">
            {money.lines.map((line, i) => (
              <li
                key={`${line.at} ${i}`}
                className="flex items-baseline justify-between gap-4 border-t border-foreground/10 py-2 first:border-t-0"
              >
                <span className="min-w-0 wrap-anywhere">
                  <span className="block text-xl">{what(line)}</span>
                  <span className={hint}>
                    {day(line.at)}
                    {line.paise !== null && ` · ${rupees(Math.abs(line.paise), locale)}`}
                  </span>
                </span>
                {/* The kind says which way it went, whatever sign the server gives it. */}
                <span className="shrink-0 text-xl font-semibold tabular-nums">
                  {line.kind === "used" ? "−" : "+"}
                  {t.minutes(count(Math.abs(line.minutes), locale))}
                </span>
              </li>
            ))}
          </ul>
        </Fold>
      )}
    </section>
  );
}
