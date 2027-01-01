import type { Metadata } from "next";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { SetupScreen } from "./setup-screen";

export const metadata: Metadata = { title: "Setting up" };

export default function SetupPage() {
  return (
    <Screens>
      <main
        data-wide
        className="mx-auto flex w-full max-w-md flex-1 flex-col gap-8 px-6 py-8 wide:max-w-none wide:p-0"
      >
        <Fresh>
          <SetupScreen />
        </Fresh>
      </main>
    </Screens>
  );
}
