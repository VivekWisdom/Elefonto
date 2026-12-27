import { whatsAppDigits, whatsAppLink } from "./contacts.ts";
import type { Language } from "./languages.ts";
import type { Me, Person } from "./people.ts";
import { messageToConnect } from "./to-them.ts";

/** Someone who was just added. The number is from the user's contacts, and stays in the page. */
export type Added = { person: Person; phone: string };

/** Never anyone under 18. The practice person is played by the user. */
export function mayBeInvited(people: Added[]) {
  return people.filter(({ person }) => person.is_adult && !person.is_practice);
}

/** The owner's own space has no Google account, and signing in there would open another one. */
export function canInvite(me: Me) {
  return me.signed_in || me.is_visitor;
}

export type Invitation = {
  link: string;
  /** In the language of the user's screens: it is the user who writes to them. */
  message: string;
  /** Opens a chat with them in WhatsApp, with both filled in. Null if their number isn't sure. */
  chat: string | null;
};

/**
 * Makes an invitation between accounts through `send`. Our server learns whom it is for by their ID
 * and never gets the number. Nothing is sent to them: the user does that in WhatsApp.
 */
export async function makeInvitation(
  { person, phone }: Added,
  sender: { adult: boolean; timezone: string },
  send: (path: string, json: object) => Promise<{ code: string }>,
  site: string,
  language: Language,
): Promise<Invitation> {
  const { code } = await send(`/api/people/${person.id}/connect`, sender);
  // After the # so that it never reaches a server log.
  const link = new URL(`/connect#${code}`, site).href;
  const message = messageToConnect(language, person.name);
  const digits = whatsAppDigits(phone, person.timezone);
  return { link, message, chat: digits && whatsAppLink(digits, `${message}\n${link}`) };
}
