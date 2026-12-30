export const TABS = [
  { href: "/", name: "today" },
  { href: "/calendar", name: "calendar" },
  { href: "/people", name: "people" },
  { href: "/settings", name: "settings" }, // My voice opens from here
] as const;

type Tab = (typeof TABS)[number]["href"];

/** Pages that belong to a tab, whatever their address begins with. */
const INSIDE: Record<string, Tab> = {
  "/": "/",
  "/voice": "/settings",
  "/long-calls": "/settings",
  "/admin": "/settings",
  "/admin/features": "/settings",
  "/numbers": "/settings",
  "/calendar/week": "/people", // the groups are in Circles. The calendar only has a link to them
};

/** The tab that a page is in, or null for a page in none. */
export function tabOf(path: string): Tab | null {
  if (INSIDE[path]) return INSIDE[path];
  return TABS.find(({ href }) => href !== "/" && path.startsWith(href))?.href ?? null;
}
