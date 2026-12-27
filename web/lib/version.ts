/** What this website was built from: a short commit, or else the day. Nothing else may show. */
export function builtFrom(commit: string | undefined, today: Date) {
  const known = commit?.trim() ?? "";
  return /^[0-9a-f]{7,64}$/.test(known) ? known.slice(0, 7) : today.toISOString().slice(0, 10);
}
