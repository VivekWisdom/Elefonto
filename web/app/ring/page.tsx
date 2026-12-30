import { Suspense } from "react";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { isByPhone } from "@/lib/phones";
import { RingScreen } from "./ring-screen";

export default function RingPage({ searchParams }: PageProps<"/ring">) {
  return (
    <Screens>
      <Suspense>
        {searchParams.then(({ person, setup, link, by, way }) => (
          <Fresh>
            <RingScreen
              personId={typeof person === "string" ? person : null}
              inSetup={setup === "1"}
              byLink={link === "1"}
              by={isByPhone(by) ? by : null}
              way={way === "live" || way === "both" ? way : "recorded"}
            />
          </Fresh>
        ))}
      </Suspense>
    </Screens>
  );
}
