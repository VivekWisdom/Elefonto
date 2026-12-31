"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useAsked, useMe } from "@/components/screens";
import { ApiError, useLoad } from "@/lib/api";
import type { Person } from "@/lib/people";
import { isByPhone, keptTogether, ringsApp, ringsPhone, type Ways } from "@/lib/phones";
import { PhoneCall } from "./phone-call";

const never = (error: ApiError | true | null) => error instanceof ApiError && error.status === 404;

/**
 * Asks which way there is to their phone, and goes it. Only Sarvam's agent is this page's own: for the
 * other ways the AI is in the room, which `/ring` knows, and someone with an account is rung on `/talk`.
 */
export function PhoneScreen({
  personId,
  ordinary = false,
}: {
  personId: string;
  /** They chose the ordinary phone of someone whose phone has our app. */
  ordinary?: boolean;
}) {
  const router = useRouter();
  const me = useMe();
  const asked = useAsked();
  const id = encodeURIComponent(personId);
  const { data: person, failed, reload } = useLoad<Person>(personId ? `/api/people/${id}` : null);
  const may = person !== null && ringsPhone(person, me);
  const ways = useLoad<Ways>(may ? `/api/people/${person.id}/ways` : null);
  // A call that goes on, or has just ended here, comes before the question how to begin one.
  const [begun, setBegun] = useState(false);
  const goesOn = begun || (may && keptTogether(person.id) !== null);
  const way = goesOn ? "agent" : ways.data?.way;
  const inApp = person !== null && ringsApp(person) && !ordinary && !goesOn;

  const link = `/ring?person=${id}&link=1`;
  const elsewhere = !personId
    ? "/people"
    : !person || !asked
      ? null
      : person.connection === "on" || way === "app"
        ? `/talk?person=${id}`
        : inApp
          ? `/ring?person=${id}`
          : !may || never(ways.failed) // no phones are rung for this user, or for this person
            ? link
            : isByPhone(way)
              ? `/ring?person=${id}&by=${way}`
              : null;
  useEffect(() => {
    if (elsewhere) router.replace(elsewhere);
  }, [elsewhere, router]);

  if (elsewhere) return <Loading />;
  if (!person) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  if (!ways.data && !goesOn) {
    return ways.failed ? <LoadFailed error={ways.failed} onRetry={ways.reload} /> : <Loading />;
  }
  return (
    <PhoneCall
      person={person}
      ways={ways.data}
      onBegin={() => setBegun(true)}
      onChange={() => {
        reload();
        ways.reload();
      }}
    />
  );
}
