"use client";

import { useState } from "react";
import { Fold } from "@/components/fold";
import { api } from "@/lib/api";
import { hint, label, secondary } from "@/lib/ui";
import { AskFirst, Said } from "./ask-first";
import { type FeatureName, FEATURES, t } from "./texts";

export type Feature = { feature: FeatureName; state: "not_set_up" | "off" | "on" };
type Props = { all: Feature[]; canSwitch: boolean; onChange: () => void };

/** What the server allows can be switched off here, and on again. The rest is only named. */
export function Features({ all, canSwitch, onChange }: Props) {
  const [asking, setAsking] = useState<FeatureName | null>(null);
  /** The one that was asked about last: its button gets the keyboard back. */
  const [asked, setAsked] = useState<FeatureName | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const here = all.filter(({ state }) => state !== "not_set_up");
  const missing = all.filter(({ state }) => state === "not_set_up");

  async function change(feature: FeatureName, on: boolean) {
    setBusy(true);
    setFailed(false);
    try {
      await api("/api/admin/feature", { method: "PUT", json: { feature, on } });
    } catch {
      setFailed(true);
    } finally {
      onChange();
      setAsking(null);
      setBusy(false);
    }
  }

  function press({ feature, state }: Feature) {
    if (busy) return;
    if (state === "off") return void change(feature, true);
    setAsking(feature);
    setAsked(feature);
  }

  return (
    <Fold title={t.featuresOff(here.filter(({ state }) => state === "off").length)}>
      <ul className="flex flex-col divide-y divide-foreground/10">
        {here.map(({ feature, state }) => (
          <li key={feature} className="py-2">
            {asking === feature ? (
              <AskFirst
                question={t.askOff(FEATURES[feature].name)}
                yes={t.switchOff}
                busy={busy}
                onYes={() => void change(feature, false)}
                onNo={() => setAsking(null)}
              >
                <p className="text-lg">
                  {FEATURES[feature].stops} {t.soon}
                </p>
              </AskFirst>
            ) : (
              <div className="flex items-center justify-between gap-3">
                <p className="min-w-0 text-lg">
                  {FEATURES[feature].name}{" "}
                  <span className={state === "off" ? "font-semibold text-danger" : "text-muted"}>
                    {state === "off" ? t.off : t.on}
                  </span>
                </p>
                {canSwitch && (
                  <button
                    type="button"
                    autoFocus={asked === feature}
                    // Not `disabled`, which would take the keyboard away from it.
                    aria-disabled={busy}
                    aria-label={`${state === "on" ? t.switchOff : t.switchOn}: ${FEATURES[feature].name}`}
                    onClick={() => press({ feature, state })}
                    className={small}
                  >
                    {state === "on" ? t.switchOff : t.switchOn}
                  </button>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
      <Said failed={failed ? t.failed : null} />
      {missing.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className={label}>{t.elsewhere}</h3>
          <ul className="flex flex-col gap-2">
            {missing.map(({ feature }) => (
              <li key={feature} className="text-lg wrap-anywhere">
                {FEATURES[feature].name}{" "}
                <span className={hint}>{FEATURES[feature].needs}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Fold>
  );
}

export const small = `${secondary} w-auto! min-h-12! shrink-0 px-4! text-lg! whitespace-nowrap`;
