import { hearApp, inPhoneApp, type Picked, tellApp } from "./phone-app.ts";
import { INDIA } from "./times.ts";

/** Chrome's own picker on Android. Like the app's, it hands over only the people who were chosen. */
type Contacts = {
  select: (
    properties: string[],
    options: { multiple: boolean },
  ) => Promise<{ name?: string[]; tel?: string[] }[]>;
};

function picker(): Contacts | undefined {
  return (globalThis.navigator as { contacts?: Contacts } | undefined)?.contacts;
}

export function canPickContacts() {
  return inPhoneApp() || picker() !== undefined;
}

/** Signs that no name here may have, because calls say it. As in `clean_name`, core/lines.py. */
const NOT_IN_NAMES = /[।.!?<>[\]{}\s]+/g;

const nameOf = (text: string) =>
  [...text.replace(NOT_IN_NAMES, " ").trim()].slice(0, 40).join("").trim();

/** Nameless ones are left out, and someone who was picked twice is there once. */
export function tidy(people: Picked[]) {
  const seen = new Set<string>();
  return people
    .map(({ name, phone }) => ({ name: nameOf(name), phone: phone.trim() }))
    .filter(({ name, phone }) => {
      const key = `${name}\n${phone}`;
      return name !== "" && !seen.has(key) && seen.add(key);
    });
}

const plain = (text: string) => text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Whether a name has what the user looks for, in any place. */
export function hasName({ name }: { name: string }, wanted: string) {
  return plain(name).includes(plain(wanted.trim()));
}

/** What contacts don't hold, and nobody may guess: it decides hours, chat and mood notes. */
export type Details = { relation: string; age_group: string; timezone: string };
export type Row = Picked & Details & { ticked: boolean };

/**
 * Saves the ticked ones, one after another, through `send`. Their numbers stay in the page: only
 * what is listed here goes to our server. `done` is told each time, so that trying again after a
 * failure adds nobody twice.
 */
export async function addTicked<Added>(
  rows: Row[],
  language: string,
  send: (json: Details & { name: string; language: string }) => Promise<Added>,
  done: (row: Row, added: Added) => void,
) {
  for (const row of rows) {
    if (!row.ticked) continue;
    const { name, relation, age_group, timezone } = row;
    done(row, await send({ name, relation, age_group, timezone, language }));
  }
}

const INDIAN_MOBILE = /^[6-9]\d{9}$/;

/**
 * The digits that WhatsApp's own links need: the country's code first, and no "+". Null if that
 * isn't sure. A number without a country is taken as Indian only for someone who lives in India,
 * because the wrong country would send the invitation to a stranger.
 */
export function whatsAppDigits(phone: string, theirZone: string) {
  const written = phone.replace(/[\s\u00a0\u200e\u200f\u202a-\u202e()./-]/g, "");
  if (!/^\+?\d+$/.test(written)) return null;
  const abroad = written.startsWith("+") ? written.slice(1) : written.match(/^00([1-9].*)$/)?.[1];
  if (abroad) {
    const right = abroad.startsWith("91")
      ? INDIAN_MOBILE.test(abroad.slice(2))
      : /^[1-9]\d{7,14}$/.test(abroad);
    return right ? abroad : null;
  }
  const local = written.replace(/^(?:0|91(?=\d{10}$))/, "");
  return theirZone === INDIA && INDIAN_MOBILE.test(local) ? `91${local}` : null;
}

export function whatsAppLink(digits: string, text: string) {
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}

/** Opens the phone's picker. Returns what stops waiting for the answer. */
export function pickContacts(found: (people: Picked[]) => void) {
  if (inPhoneApp()) {
    const stop = hearApp((message) => {
      if (message.type !== "contacts") return;
      stop();
      found(tidy(message.people));
    });
    tellApp({ type: "pick-contacts" });
    return stop;
  }
  picker()
    ?.select(["name", "tel"], { multiple: true })
    .then(
      (people) =>
        found(tidy(people.map(({ name, tel }) => ({ name: name?.[0] ?? "", phone: tel?.[0] ?? "" })))),
      () => {}, // closed without choosing anyone
    );
  return () => {};
}
