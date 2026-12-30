"use client";

import { useLoad } from "@/lib/api";
import type { Person } from "@/lib/people";
import { type PersonTimes, whyNone } from "@/lib/timed-calls";
import { hint, quiet } from "@/lib/ui";
import { AskFirst } from "./ask-first";
import { above, wideForm } from "./columns";
import { LoadFailed } from "./load-failed";
import { Loading } from "./loading";
import { NumberForm } from "./number-form";
import { useWords } from "./screens";
import { TimedCallForm } from "./timed-call-form";
import type { When } from "./when-fields";

type Props = {
  person: Person;
  when: When;
  page?: boolean;
  onDone: (day: string) => void;
  onCancel: () => void;
};

/** A new call by the AI, or what stands in its way: mostly their yes. */
export function NewTimedCall({ person, ...form }: Props) {
  const words = useWords();
  const path = `/api/people/${person.id}/timed-calls`;
  const { data: times, failed, reload } = useLoad<PersonTimes>(path);
  if (!times) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  const noNumber = times.cannot === "no_number" || (times.cannot === null && !times.number);
  if (times.on && times.cannot === null && times.number) return <TimedCallForm person={person} times={times} {...form} />;
  return (
    <div className={`flex flex-col gap-4 ${form.page ? wideForm : ""}`}>
      <div className={`flex flex-col gap-4 ${above}`}>
        <p className={hint}>{words.timed.about}</p>
        <p className="text-xl">{noNumber ? words.aiLine.no_number : (whyNone(times.cannot, words) ?? words.didntSave)}</p>
        {times.cannot === "not_told" && <AskFirst person={person} forPhone onDone={reload} />}
        {times.on && noNumber && <NumberForm person={person} onDone={reload} />}
        <button type="button" onClick={form.onCancel} className={quiet}>
          {words.cancel}
        </button>
      </div>
    </div>
  );
}
