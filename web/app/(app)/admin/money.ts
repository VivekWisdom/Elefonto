import { t } from "./texts";

/** Our own estimate, in rupees before GST. */
export function rupees(amount: number) {
  if (amount > 0 && amount < 0.01) return t.lessThan;
  const digits = { minimumFractionDigits: 2, maximumFractionDigits: 2 };
  return `₹${amount.toLocaleString("en-IN", digits)}`;
}

/** An amount that somebody chose. */
export const whole = (amount: number) => `₹${amount.toLocaleString("en-IN")}`;

export type Used = { unit: string; amount: number };

// Sarvam's prices are for a million, so not in lakhs.
const short = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });

/** Such as "12 minutes heard" or "1.2M tokens in". */
export function used({ unit, amount }: Used) {
  const names: Record<string, string> = t.units;
  if (unit === "seconds") return `${short.format(amount / 60)} ${t.minutes}`;
  return `${short.format(amount)} ${names[unit] ?? unit}`;
}
