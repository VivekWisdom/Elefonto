import type { Metadata } from "next";
import app from "../../../app.config.json";
import { alone } from "@/components/alone";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { ConnectScreen } from "./connect-screen";

export const metadata: Metadata = {
  title: app.name,
  robots: { index: false },
  referrer: "no-referrer",
};

export default function ConnectPage() {
  return (
    <Screens>
      <main className={`${alone} gap-8 px-6 py-8`}>
        <Fresh>
          <ConnectScreen />
        </Fresh>
      </main>
    </Screens>
  );
}
