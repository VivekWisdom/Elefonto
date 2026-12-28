import { type NextRequest, NextResponse } from "next/server";

/** On Vercel the API has the same address as the website. */
const apiOf = (request: NextRequest) =>
  process.env.API_ORIGIN ??
  (process.env.VERCEL ? request.nextUrl.origin : "http://127.0.0.1:8000");

/**
 * The admin page looks to everyone but the owner like an address that doesn't exist. The API alone
 * knows who that is. If it can't be asked, the page itself finds out, and shows no more than this.
 */
export async function proxy(request: NextRequest) {
  const cookie = request.headers.get("cookie") ?? "";
  const asked = await fetch(`${apiOf(request)}/api/admin`, {
    headers: { cookie },
    signal: AbortSignal.timeout(5000),
  }).catch(() => null);
  if (asked?.status !== 404) return NextResponse.next();
  return NextResponse.rewrite(new URL("/no-such-page", request.url));
}

export const config = { matcher: ["/admin", "/numbers"] };
