/** The code in a link we were opened with, or in a line someone pasted. Null if there is none. */
export function codeIn(text: string | null | undefined): string | null {
  const found = text?.match(/[?&]code=([^&#\s]+)/)?.[1];
  // A code from signing in is not an invite code.
  if (!found || text?.includes("://signed-in")) return null;
  try {
    return decodeURIComponent(found);
  } catch {
    return null;
  }
}

/** The one-time code in the link that signing in comes back with: `<scheme>://signed-in?code=`. */
export function signInCode(url: string | null | undefined, scheme: string): string | null {
  return url?.match(new RegExp(`^${scheme}://signed-in/?\\?code=([A-Za-z0-9_-]{1,200})$`))?.[1] ?? null;
}

const CONNECT_CODE = /^[A-Za-z0-9_-]{1,200}$/;

/**
 * The code of an invitation between two accounts, in a link or in a message someone pasted:
 * `<site>/connect#code`, or from the page's own button `<scheme>://connect?invite=code`. Only our
 * main address counts.
 */
export function connectCode(text: string | null | undefined, scheme: string, site: string) {
  for (const link of text?.split(/\s+/) ?? []) {
    for (const start of [`${site}/connect#`, `${scheme}://connect?invite=`]) {
      const code = link.startsWith(start) ? link.slice(start.length) : "";
      if (CONNECT_CODE.test(code)) return code;
    }
  }
  return null;
}

/** Where the website's screens begin. The code stays after the "#", so it reaches no server log. */
export function startAt(site: string, invite: string | null) {
  return invite ? `${site}/connect#${invite}` : `${site}/`;
}

const PAGE = /^(\/(live|long-call)#[0-9a-f-]{36}|\/people\/\d{1,12}|\/long-calls)$/;

/** The page behind the phone's own notice about a long call, whose button opens `<scheme>://long-calls`. */
export function pageInLink(url: string | null | undefined, scheme: string): string | null {
  return url === `${scheme}://long-calls` ? "/long-calls" : null;
}

/**
 * The page behind a line on the phone that was pressed, from what came with it. Only these few of our
 * own: the same list as in `web/lib/phone-app.ts`.
 */
export function pageBehind(data: unknown): string | null {
  const page = (data as { open?: unknown } | null | undefined)?.open;
  return typeof page === "string" && PAGE.test(page) ? page : null;
}
