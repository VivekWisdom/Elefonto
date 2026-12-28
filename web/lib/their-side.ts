/**
 * The other side of a practice call. Only the user may answer it: the practice person never agreed to
 * anything, and can have any name. The server decides (`api/practice.py`), and nothing here can.
 */

/** Splits what stands after the "#": the call, and the phone app's ticket if there is one. */
export function readHash(hash: string) {
  const [id = "", ticket] = hash.replace(/^#/, "").split(".");
  return { id, ticket: ticket || null };
}

/**
 * From the phone app, whose page opens it in the phone's own browser. That one doesn't know the user,
 * so it gets a ticket that works once, within a minute. False if there is none.
 */
export async function openFromApp(call: { id: string; host_key: string }, link: string) {
  const response = await fetch(`/api/calls/${call.id}/ticket`, {
    method: "POST",
    headers: { "X-Host-Key": call.host_key },
  }).catch(() => null);
  if (!response?.ok) return false;
  const { ticket }: { ticket: string } = await response.json();
  window.open(`${link}.${ticket}`, "_blank");
  return true;
}

let asked: { hash: string; answer: Promise<boolean> } | null = null;

/**
 * Whether this browser may answer. A ticket is spent here and taken out of the address, so that a copy
 * of the address is worth nothing. Without an answer it is true: answering asks the server again.
 */
export function mayAnswer(): Promise<boolean> {
  const { hash, pathname, search } = window.location;
  const { id, ticket } = readHash(hash);
  // React may ask twice, and a ticket works only once.
  if (asked && (asked.hash === hash || (!ticket && asked.hash.startsWith(`#${id}.`)))) return asked.answer;
  if (ticket) window.history.replaceState(null, "", `${pathname}${search}#${id}`);
  const answer = fetch(`/api/calls/${encodeURIComponent(id)}/side`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticket }),
  }).then(
    (response) => response.status !== 403,
    () => true,
  );
  asked = { hash, answer };
  return answer;
}
