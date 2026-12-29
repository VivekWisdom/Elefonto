import type { Metadata } from "next";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { JudgesScreen } from "./judges-screen";
import { t } from "./texts";

export const metadata: Metadata = {
  title: t.title,
  robots: { index: false },
  referrer: "no-referrer",
};

export default function JudgesPage() {
  return (
    <main lang="en" className="mx-auto flex w-full max-w-md flex-1 flex-col gap-8 px-6 py-8 lg:max-w-4xl lg:py-14">
      <Screens>
        <Fresh>
          <JudgesScreen />
        </Fresh>
      </Screens>
    </main>
  );
}
