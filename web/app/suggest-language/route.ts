import { fromPlace } from "@/lib/offer";

/**
 * Answers with the code of one language, or with nothing. Vercel says which state the request seems
 * to come from. That is read here once: it is never kept, logged or sent on, and neither is the
 * address. No cache may hold the answer, or the next person would get it.
 */
export async function GET(request: Request) {
  const language = fromPlace(
    request.headers.get("x-vercel-ip-country"),
    request.headers.get("x-vercel-ip-country-region"),
  );
  return new Response(language ?? null, {
    status: language ? 200 : 204,
    headers: { "Content-Type": "text/plain", "Cache-Control": "private, no-store" },
  });
}
