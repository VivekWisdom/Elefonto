import type { Words } from "./words/index.ts";

/** What a notification says, by its kind in `notify.py`. */
export function saysOf({ notify, numbers, account, family, texts, guard, longCalls }: Words) {
  const { emergency, rang, onLine, chatted, asked, ready, wrote, works, timed, notReached, dayFull, missed, unanswered, reported } = notify;
  const { timedBrings, noOwnNumber, noMinutes, freeNow, wasFree, callOver, unused15, unused7 } = notify;
  return {
    ...{ emergency, rang, on_line: onLine, chatted, asked, ready, wrote, test: works },
    ...{ timed, not_reached: notReached, day_full: dayFull, missed },
    ...{ timed_brings: timedBrings, no_own_number: noOwnNumber, no_minutes: noMinutes },
    ...{ free_now: freeNow, was_free: wasFree, call_over: callOver },
    ...{ unused_15: unused15, unused_7: unused7 },
    ...{ direct: account.callsYou, direct_missed: unanswered, broken: numbers.broken, answered: family.answered },
    ...{ nearly_spent: numbers.nearlySpent, spent: numbers.allSpent, reported },
    ...{ long_call: longCalls.says, long_call_fine: longCalls.saysFine },
    long_call_over: longCalls.saysOver,
    ready_texts: texts.ready,
    ...{ guard_rings: guard.says.rings, guard_away: guard.says.away, guard_worry: guard.says.worry },
    ...{ guard_message: guard.says.message, guard_danger: guard.says.danger },
  };
}

/** Runs in the browser, so it can use nothing from this file, only APP and TEXTS. */
export const worker = `function () {
  self.addEventListener("install", () => self.skipWaiting());

  self.addEventListener("push", (event) => {
    const { kind, name, language, open, tag, texts } = event.data.json();
    const { lang, someone, says } = TEXTS[language] ?? TEXTS.en;
    const title = kind === "test" ? APP : (name ?? someone);
    // Browsers keep the script they got when notifications were turned on. This fetches today's texts.
    event.waitUntil(self.registration.update().catch(() => {}));
    // An open page then shows it at once, instead of the next time it asks.
    if (kind === "direct" || kind === "guard_rings") {
      event.waitUntil(
        self.clients.matchAll({ type: "window" }).then((pages) => {
          for (const page of pages) page.postMessage("ringing");
        }),
      );
    }
    // The alert about the same person comes instead of "They're on the phone with the AI now", and
    // instead of "Free to talk with you now".
    if (kind === "emergency") {
      event.waitUntil(
        self.registration.getNotifications().then((shown) => {
          for (const one of shown) {
            if (["on_line", "free_now"].includes(one.data?.kind) && one.title === title) one.close();
          }
        }),
      );
    }
    event.waitUntil(
      self.registration.showNotification(title, {
        body: says[texts ? kind + "_texts" : kind] ?? says[kind] ?? "",
        lang,
        icon: "/icon-192.png?v=2",
        badge: "/badge-96.png",
        tag,
        renotify: Boolean(tag),
        requireInteraction: kind === "emergency" || kind === "guard_danger",
        data: { open, kind },
      }),
    );
  });

  self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    const { href } = new URL(event.notification.data.open, self.location.origin);
    event.waitUntil(
      (async () => {
        const pages = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
        // Never move a page that is open: it may be in a call.
        const there = pages.find((page) => page.url === href);
        await (there ? there.focus() : self.clients.openWindow(href));
      })(),
    );
  });
}`;
