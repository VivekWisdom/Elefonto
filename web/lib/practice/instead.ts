import type { CallLanguage } from "../call-languages";

const FULL = ["busy", "visitor_limit", "network_limit", "everyone_limit", "day_limit"] as const;
/** Why there is no live call right now, as the API says it. All but `busy` last until tomorrow. */
export type Full = (typeof FULL)[number];

/** Or she was rung live and didn't pick up, because no worker was there that can play her. */
export type NoLive = Full | "away";

export const asFull = (said: unknown) => FULL.find((one) => one === said);

/** Where someone goes for whom there is no live call right now. It is no error, so none is shown. */
export function insteadOfLive(full: Full, language?: CallLanguage) {
  return `/try?full=${full}${language ? `&in=${language}` : ""}`;
}
