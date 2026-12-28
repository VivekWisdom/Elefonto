"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ownApi, whyFull } from "@/lib/api";
import { type Full, insteadOfLive } from "@/lib/practice/instead";
import { primary, secondary } from "@/lib/ui";
import { remembered, useWords } from "./screens";

const OWNER = "#code=";

/** Loads afresh, so that nothing Next kept from before they had a space is shown. */
export function enter(to?: string) {
  if (to) window.location.assign(to);
  else window.location.reload();
}

/** Opens a private space, in the language last used here. Nothing is stored about anyone until they press this. */
export function TryIt({
  to,
  className = "",
  main,
}: {
  to?: string;
  className?: string;
  /** Once they have seen the recorded call. Before that, `TryMammi` is the main button. */
  main?: boolean;
}) {
  const t = useWords();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [full, setFull] = useState<Full | null>(null);
  const router = useRouter();
  const alreadyThere = usePathname() === "/try";

  // The owner's private link. After the # so that it never reaches a server log.
  useEffect(() => {
    if (!window.location.hash.startsWith(OWNER)) return;
    const code = decodeURIComponent(window.location.hash.slice(OWNER.length));
    window.history.replaceState(null, "", window.location.pathname);
    ownApi("/api/visit", { method: "POST", json: { code } }).then(
      () => enter(to),
      () => setError(t.welcome.badLink),
    );
  }, [to, t]);

  async function open() {
    setBusy(true);
    setError(null);
    setFull(null);
    try {
      await ownApi("/api/visit", { method: "POST" });
      const language = remembered();
      if (language !== "en") await ownApi("/api/me", { method: "PATCH", json: { language } });
      // Setup begins with that call, so it goes on after it.
      if (main) await ownApi("/api/me/setup", { method: "PUT", json: { step: "kept" } }).catch(() => null);
      enter(to);
    } catch (reason) {
      const why = whyFull(reason);
      if (why && !alreadyThere) return router.push(insteadOfLive(why));
      setFull(why);
      if (!why) setError(t.welcome.failed);
      setBusy(false);
    }
  }

  return (
    <div className={`flex flex-col gap-3 ${className}`}>
      {error && (
        <p role="alert" className="text-xl text-danger">
          {error}
        </p>
      )}
      {full && (
        <p role="status" className="text-xl">
          {t.limits[full]}
        </p>
      )}
      <button
        type="button"
        onClick={open}
        disabled={busy}
        aria-busy={busy}
        className={main ? primary : secondary}
      >
        {busy ? t.welcome.opening : t.welcome.open}
      </button>
    </div>
  );
}
