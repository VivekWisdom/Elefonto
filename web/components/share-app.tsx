"use client";

import { useState } from "react";
import { GET, linkToShare, ofThisSite } from "@/lib/get-app";
import { tellApp } from "@/lib/phone-app";
import { hint, quiet, secondary } from "@/lib/ui";
import app from "../../app.config.json";
import { useInPhoneApp } from "./phone-app";
import { useWords } from "./screens";

/** Passing the app on. Nothing shows while there is nowhere to download it. */
export function ShareApp({ link = linkToShare(ofThisSite(app)) }: { link?: string | null }) {
  const words = useWords();
  const t = words.share;
  const inApp = useInPhoneApp();
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!link) return null;
  const to = link;

  async function share() {
    // The app's web view has no share sheet of its own. Every version that shows this site can open one.
    if (inApp) return tellApp({ type: "share", text: to });
    if (typeof navigator.share === "function") {
      try {
        return await navigator.share({ title: app.name, url: to });
      } catch (reason) {
        // Closing the sheet without sending is a choice, not an error.
        if (reason instanceof DOMException && reason.name === "AbortError") return;
      }
    }
    try {
      await navigator.clipboard.writeText(to);
      setCopied(true);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }

  return (
    <section className="flex flex-col gap-2">
      <button type="button" onClick={share} className={secondary}>
        {t.title}
      </button>
      <p role="status" className="text-center text-lg font-semibold empty:hidden">
        {copied && words.copied}
      </p>
      {/* Then they can still copy it by hand. */}
      {failed && <p className="text-center text-xl wrap-anywhere">{to}</p>}
      {/* A plain link: Next would fetch the download ahead of a press. */}
      {!inApp && (
        <a href={GET} className={`${quiet} flex items-center justify-center`}>
          {t.get}
        </a>
      )}
      <p className={hint}>{t.allow}</p>
    </section>
  );
}
