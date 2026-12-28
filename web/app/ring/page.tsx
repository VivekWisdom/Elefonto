import { Suspense } from "react";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { RingScreen } from "./ring-screen";

export default function RingPage({ searchParams }: PageProps<"/ring">) {
  return (
    <Screens>
      <Suspense>
        {searchParams.then(({ person, setup, link, way }) => (
          <Fresh>
            <RingScreen
              personId={typeof person === "string" ? person : null}
              inSetup={setup === "1"}
              byLink={link === "1"}
              way={way === "live" || way === "both" ? way : "recorded"}
            />
          </Fresh>
        ))}
      </Suspense>
    </Screens>
  );
}
