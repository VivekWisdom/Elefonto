"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Back } from "@/components/back";
import { Column, Columns, sheet } from "@/components/columns";
import { EndCall, MakeCall, SendTheLink, useOpenCall, WhoIsHere } from "@/components/family-call-panel";
import { Loading } from "@/components/loading";
import { useAsked, useMe, useWords } from "@/components/screens";
import { type Hosting, hosting } from "@/lib/family/kept";
import { goOnHere } from "@/lib/focus";
import { title } from "@/lib/ui";

/** A family call without a circle: the link, and who has come. Nobody is rung from here. */
export function StartFamilyCall() {
  const words = useWords();
  const t = words.familyCall;
  const router = useRouter();
  const me = useMe();
  const asked = useAsked();
  // Undefined until the browser has been asked. The page itself is made beforehand.
  const [call, setCall] = useState<Hosting | null | undefined>(undefined);
  const may = me?.can_family_call;

  // eslint-disable-next-line react-hooks/set-state-in-effect -- only the browser knows
  useEffect(() => setCall(hosting()), []);
  useEffect(() => {
    if (asked && !may) router.replace("/people");
  }, [asked, may, router]);

  if (!me || !may || call === undefined) return <Loading />;
  return (
    <>
      <Back to="/people">{words.backToPeople}</Back>
      {call ? (
        <Open key={call.id} call={call} onChange={setCall} />
      ) : (
        <Columns>
          <Column>
            <header className="flex flex-col gap-3">
              <h1 className={title}>{t.title}</h1>
              <p className="text-xl">{t.about}</p>
              <p className="text-xl font-semibold">{t.nobodyRung}</p>
            </header>
          </Column>
          <Column className={sheet}>
            <MakeCall first={me.language === "en" ? null : me.language} onMade={setCall} />
          </Column>
        </Columns>
      )}
    </>
  );
}

function Open({ call, onChange }: { call: Hosting; onChange: (call: Hosting | null) => void }) {
  const t = useWords().familyCall;
  const { people, end } = useOpenCall(call, onChange);
  return (
    <div ref={goOnHere} tabIndex={-1} className="flex flex-col gap-6 outline-none wide:w-(--wide) wide:max-w-none!">
      <Columns>
        <Column>
          <header className="flex flex-col gap-3">
            <h1 className={title}>{t.open}</h1>
            <p className="text-xl">{t.nobodyRung}</p>
          </header>
          <SendTheLink code={call.code} />
        </Column>
        <Column>
          <WhoIsHere people={people} code={call.code} />
          <EndCall onEnd={end} />
        </Column>
      </Columns>
    </div>
  );
}
