"use client";

import { notFound } from "next/navigation";
import { useState } from "react";
import { Back } from "@/components/back";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useLoad } from "@/lib/api";
import { hint, title } from "@/lib/ui";
import { Accounts } from "./accounts";
import { Changes } from "./changes";
import { DailyLimit } from "./budget";
import { AllCosts } from "./costs";
import { Counts } from "./counts";
import { Elephant } from "./elephant";
import { type Feature, Features } from "./features";
import { HowItIs } from "./health";
import { Numbers } from "./numbers";
import { type Line, PhoneNumbers } from "./phone-numbers";
import { elephant, t } from "./texts";
import { Wrote } from "./wrote";

type Overview = {
  /** False before the database has the tables of this page. */
  ready: boolean;
  lines: Line[];
  /** The space that opens with the owner's code is there, and doesn't have the number. */
  first_space: boolean;
  features: Feature[];
};

/**
 * Where the owner runs the service. For anyone else the API answers as for an address that doesn't
 * exist, and so does this. `counts`: how calls ended is open from the start.
 */
export function AdminScreen({ counts }: { counts?: boolean }) {
  const { data, failed, reload } = useLoad<Overview>("/api/admin");
  if (failed && failed !== true && failed.status === 404) notFound();
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return (
    <div lang="en" className="flex flex-col gap-8">
      <header className="flex flex-col gap-3">
        <Back to="/settings">{t.settings}</Back>
        <h1 className={title}>{t.title}</h1>
        <p className={hint}>{t.about}</p>
        {!data.ready && <p className="border-l-4 border-danger pl-4 text-lg">{t.notReady}</p>}
      </header>
      <Numbers of={data} />
      <PhoneNumbers
        lines={data.lines}
        canLink={data.ready}
        firstSpace={data.first_space}
        onChange={reload}
      />
      <div>
        <Opens title={t.costs}>
          <AllCosts />
        </Opens>
        <Opens title={t.dailyLimit}>
          <DailyLimit onChange={reload} />
        </Opens>
        <Features all={data.features} canSwitch={data.ready} onChange={reload} />
        <Accounts canSearch={data.ready} onChange={reload} />
        <Fold title={t.going} open={counts}>
          <Counts />
        </Fold>
        <Opens title={elephant.title}>
          <Elephant />
        </Opens>
        <Opens title={t.health}>
          <HowItIs />
        </Opens>
        <Fold title={t.wrote}>
          <Wrote onChange={reload} />
        </Fold>
        {/* `data` is new after each change on this page, and then so is the log. */}
        <Fold title={t.changes}>
          <Changes of={data} />
        </Fold>
      </div>
    </div>
  );
}

/** Read only once somebody opens it, because the database adds it up for that. */
function Opens({ title: name, children }: { title: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <Fold title={name} onOpen={() => setOpen(true)}>
      {open && children}
    </Fold>
  );
}
