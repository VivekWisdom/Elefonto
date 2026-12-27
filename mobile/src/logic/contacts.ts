import type { Person } from "./bridge.ts";

/** A contact as the phone's picker hands it over. */
export type Picked = {
  name?: string;
  phoneNumbers?: { number?: string; label?: string; isPrimary?: boolean }[];
};

/** One person and one number: their main one, else a mobile, else the first. */
export function chosen(contact: Picked | null | undefined): Person[] {
  const numbers = (contact?.phoneNumbers ?? []).filter((each) => each.number?.trim());
  const number = (
    numbers.find((each) => each.isPrimary) ??
    numbers.find((each) => /mobile|cell/i.test(each.label ?? "")) ??
    numbers[0]
  )?.number?.trim();
  const name = contact?.name?.trim();
  return name && number ? [{ name, phone: number }] : [];
}

/** Not allowed: the person said no to the phone's own question. */
export type ContactList = { allowed: boolean; people: Person[] };

const MOST = 5000; // the page draws a line for each

/** Everyone with a name and a number, one number each. The rest of a contact stays in the phone. */
export function everyone(contacts: Picked[]): Person[] {
  return contacts.flatMap(chosen).slice(0, MOST);
}
