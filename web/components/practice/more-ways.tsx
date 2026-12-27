import { useScreenLanguage, useWords } from "@/components/screens";
import { CALL_LANGUAGE } from "@/lib/call-languages";
import type { Me } from "@/lib/people";
import { hint } from "@/lib/ui";

type Way = (text: string) => React.ReactNode;

/** Below the recorded call, for someone who wants to speak: the live one if it is on, and both sides. */
export function MoreWays({ me, live, both }: { me: Me; live: Way; both: Way }) {
  const { practice: t } = useWords();
  const { them } = CALL_LANGUAGE[useScreenLanguage()];
  return (
    <div className="flex flex-col gap-2">
      {me.mammi_can_answer && (
        <>
          {live(t.live(them))}
          <p className={hint}>{t.liveText(them)}</p>
        </>
      )}
      {both(t.bothSides)}
    </div>
  );
}
