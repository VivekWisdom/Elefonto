import { Suspense } from "react";
import { Fresh } from "@/components/fresh";
import { WeekScreen } from "./week-screen";

/** Opened from a group's card with its number, from "A new group", or for all of them. */
export default function WeekPage({ searchParams }: PageProps<"/calendar/week">) {
  return (
    <Suspense>
      {searchParams.then(({ group }) => (
        <Fresh>
          <WeekScreen
            open={group === "new" ? "new" : typeof group === "string" && /^\d+$/.test(group) ? +group : null}
          />
        </Fresh>
      ))}
    </Suspense>
  );
}
