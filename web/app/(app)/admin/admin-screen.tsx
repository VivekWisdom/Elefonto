"use client";

import Link from "next/link";
import { notFound } from "next/navigation";
import { useState } from "react";
import { Back } from "@/components/back";
import { Column, Columns, folds, sheet } from "@/components/columns";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useLoad } from "@/lib/api";
import { hint, secondary, title } from "@/lib/ui";
import { Accounts } from "./accounts";
import { Changes } from "./changes";
import { DailyLimit } from "./budget";
import { AllCosts } from "./costs";
import { Counts } from "./counts";
import { type Feature, Features } from "./features";
import { HowItIs } from "./health";
import { Numbers } from "./numbers";
import { type Line, PhoneNumbers } from "./phone-numbers";
import { Reports } from "./reports";
import { TestUsers } from "./test-users";
import { t, testing } from "./texts";
import { Wrote } from "./wrote";

type Overview = {
  /** False before the database has the tables of this page. */
  ready: boolean;
  lines: Line[];
  /** The space that opens with the owner's code is there, and doesn't have the number. */
  first_space: boolean;
  features: Feature[];
  /** The page with the test steps is there. Not on the live site. */
  testing?: boolean;
  /** Reported texts that nobody has looked at. */
  open_reports?: number;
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
    <div lang="en" className="flex flex-col gap-8 wide:block">
      <Columns className="wide:grid-rows-[auto_auto_auto_1fr] wide:gap-y-6">
        <header className="flex flex-col gap-3 wide:col-span-2">
          <Back to="/settings">{t.settings}</Back>
          <h1 className={title}>{t.title}</h1>
          <p className={hint}>{t.about}</p>
          {data.testing && (
            <Link href="/admin/features" className={`${secondary} w-auto! self-start`}>
              {testing.title}
            </Link>
          )}
          {!data.ready && <p className="border-l-4 border-danger pl-4 text-lg">{t.notReady}</p>}
        </header>
        <Column className={`${sheet} wide:col-span-2 wide:empty:hidden`}>
          <Numbers of={data} />
        </Column>
        <Column className={`${sheet} wide:col-start-2`}>
          <PhoneNumbers
            lines={data.lines}
            canLink={data.ready}
            firstSpace={data.first_space}
            onChange={reload}
          />
        </Column>
        <div className={`${folds} wide:col-start-1 wide:row-span-2 wide:row-start-3`}>
          <Opens title={t.reports(data.open_reports ?? 0)}>
            <Reports onChange={reload} />
          </Opens>
          <Accounts shut={counts} canSearch={data.ready} onChange={reload} />
          <Opens title={t.costs}>
            <AllCosts />
          </Opens>
          <Opens title={t.dailyLimit}>
            <DailyLimit onChange={reload} />
          </Opens>
          <Opens title={t.testUsers}>
            <TestUsers onChange={reload} />
          </Opens>
          <Fold title={t.going} open={counts}>
            <Counts />
          </Fold>
          <Fold title={t.wrote}>
            <Wrote onChange={reload} />
          </Fold>
        </div>
        <div className={`${folds} -mt-8 wide:col-start-2 wide:mt-0`}>
          <Features all={data.features} canSwitch={data.ready} onChange={reload} />
          <Opens title={t.health}>
            <HowItIs />
          </Opens>
          {/* `data` is new after each change on this page, and then so is the log. */}
          <Fold title={t.changes}>
            <Changes of={data} />
          </Fold>
        </div>
      </Columns>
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
